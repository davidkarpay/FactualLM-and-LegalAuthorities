"""
Export normalized Florida Statutes to Parquet format for analytics.

Flattens the hierarchical structure into analytics-friendly tabular format
with each row representing a subsection node.
"""

import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Iterator, Optional

import orjson
import pandas as pd
import typer
from rich.console import Console

from schema import (
    StatutesHierarchy, NormalizedSection, SubSection, FlatSection
)


def _iter_text_nodes(section_text):
    """Yield (label_path, text) pairs from either nested or flat text."""
    # Case B: plain string (no structure)
    if isinstance(section_text, str):
        yield "(0)", section_text.strip()
        return
    # Case A: nested dict with 'subsections'
    if isinstance(section_text, dict) and "subsections" in section_text:
        def walk(node, path):
            label = str(node.get("label", "0"))
            text = (node.get("text") or "").strip()
            new_path = f"{path} > ({label})" if path else f"({label})"
            # yield this node if it has text
            if text:
                yield new_path, text
            # then children
            for child in node.get("subsections", []) or []:
                yield from walk(child, new_path)
        for child in section_text.get("subsections", []) or []:
            yield from walk(child, "")
        return
    # Unknown shape -> nothing
    return

console = Console()
app = typer.Typer()


class StatutesFlattener:
    """Flattens hierarchical statutes into flat records for analytics."""
    
    def __init__(self):
        self.flat_records: List[dict] = []
    
    def flatten_hierarchy(self, hierarchy: StatutesHierarchy) -> List[dict]:
        """Flatten the entire hierarchy into flat records."""
        
        console.print("[bold blue]Flattening statutes hierarchy...[/bold blue]")
        
        self.flat_records = []
        
        for title in hierarchy.titles:
            for chapter in title.chapters:
                for section in chapter.sections:
                    # Handle both NormalizedSection objects and dict representations
                    if hasattr(section, 'model_dump'):
                        section_dict = section.model_dump()
                    else:
                        section_dict = section
                    
                    section_records = list(self._flatten_section(
                        title, chapter, section_dict, hierarchy
                    ))
                    self.flat_records.extend(section_records)
        
        console.print(f"[green]Generated {len(self.flat_records)} flat records[/green]")
        return self.flat_records
    
    def _flatten_section(
        self, 
        title, 
        chapter, 
        section, 
        hierarchy: StatutesHierarchy
    ) -> Iterator[dict]:
        """Flatten a single section into multiple flat records."""
        
        # Use robust text node iteration that handles both raw strings and nested structures
        for label_path, node_text in _iter_text_nodes(section.get("text")):
            yield self._create_flat_record(
                title=title,
                chapter=chapter,
                section=section,
                subsection=None,
                label_path=f"{section.get('section', '')} {label_path}".strip(),
                text=node_text,
                hierarchy=hierarchy
            )
    
    
    def _create_flat_record(
        self,
        title,
        chapter,
        section,
        subsection: Optional[SubSection],
        label_path: str,
        text: str,
        hierarchy: StatutesHierarchy
    ) -> dict:
        """Create a flat record from the hierarchical components."""
        
        # Handle both object and dict representations
        if hasattr(title, 'title'):
            title_roman = title.title
            title_name = title.name
        else:
            title_roman = title.get('title', '')
            title_name = title.get('name', '')
            
        if hasattr(chapter, 'chapter'):
            chapter_num = chapter.chapter
            chapter_name = chapter.name
        else:
            chapter_num = chapter.get('chapter', 0)
            chapter_name = chapter.get('name', '')
            
        section_code = section.get('section', '')
        section_name = section.get('name', '')
        
        # Generate stable document ID
        doc_id = f"{title_roman}_{chapter_num}_{section_code}_{label_path}"
        
        # Clean up doc_id 
        doc_id = doc_id.replace(".", "_").replace(" ", "_").replace("(", "").replace(")", "").replace(">", "")
        
        # Convert HttpUrl to string if needed
        source_url = section.get('source_url', '')
        if hasattr(source_url, '__str__') and not isinstance(source_url, str):
            source_url = str(source_url)
        
        return {
            'title_roman': title_roman,
            'title_name': title_name,
            'chapter_num': chapter_num,
            'chapter_name': chapter_name or f"Chapter {chapter_num}",
            'part_name': None,  # Parts not implemented yet
            'section_code': section_code,
            'section_name': section_name,
            'label_path': label_path,
            'text': text.strip(),
            'citation': section.get('citation', ''),
            'source_url': source_url,
            'retrieved_at': section.get('retrieved_at', ''),
            'edition_year': getattr(hierarchy, 'edition_year', 2024),
            'doc_id': doc_id
        }


def export_to_parquet(
    hierarchy: StatutesHierarchy, 
    output_file: Path,
    include_empty: bool = False
) -> pd.DataFrame:
    """Export hierarchy to Parquet format."""
    
    console.print(f"[blue]Exporting to Parquet: {output_file}[/blue]")
    
    flattener = StatutesFlattener()
    flat_records = flattener.flatten_hierarchy(hierarchy)
    
    # Filter out empty records if requested
    if not include_empty:
        original_count = len(flat_records)
        flat_records = [r for r in flat_records if r.get('text', '').strip()]
        console.print(f"[yellow]Filtered out {original_count - len(flat_records)} empty records[/yellow]")
    
    # Convert to DataFrame (already have dicts, no need for model_dump)
    df = pd.DataFrame(flat_records)
    
    # Optimize data types for storage
    if not df.empty:
        # Convert datetime columns
        datetime_cols = ['retrieved_at']
        for col in datetime_cols:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col])
        
        # Convert categorical columns to save space
        categorical_cols = ['title_roman', 'chapter_name', 'citation']
        for col in categorical_cols:
            if col in df.columns:
                df[col] = df[col].astype('category')
        
        # Optimize integer columns
        int_cols = ['chapter_num', 'edition_year'] 
        for col in int_cols:
            if col in df.columns:
                df[col] = df[col].astype('int32')
    
    # Save to Parquet
    output_file.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(output_file, compression='snappy', index=False)
    
    # Print summary statistics
    console.print(f"[green]Exported {len(df)} records to {output_file}[/green]")
    
    if not df.empty:
        console.print("[cyan]Data summary:[/cyan]")
        console.print(f"  Titles: {df['title_roman'].nunique()}")
        console.print(f"  Chapters: {df['chapter_num'].nunique()}")
        console.print(f"  Sections: {df['section_code'].nunique()}")
        console.print(f"  Total text characters: {df['text'].str.len().sum():,}")
        console.print(f"  Average text length: {df['text'].str.len().mean():.1f} chars")
        
        # File size
        file_size_mb = output_file.stat().st_size / (1024 * 1024)
        console.print(f"  File size: {file_size_mb:.1f} MB")
    
    return df


def export_to_jsonl(
    hierarchy: StatutesHierarchy, 
    output_file: Path,
    include_empty: bool = False
) -> int:
    """Export hierarchy to JSONL format for search indexing."""
    
    console.print(f"[blue]Exporting to JSONL: {output_file}[/blue]")
    
    flattener = StatutesFlattener()
    flat_records = flattener.flatten_hierarchy(hierarchy)
    
    # Filter out empty records if requested
    if not include_empty:
        original_count = len(flat_records)
        flat_records = [r for r in flat_records if r.get('text', '').strip()]
        console.print(f"[yellow]Filtered out {original_count - len(flat_records)} empty records[/yellow]")
    
    # Write to JSONL
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_file, 'wb') as f:
        for record in flat_records:
            f.write(orjson.dumps(record))
            f.write(b'\n')
    
    console.print(f"[green]Exported {len(flat_records)} records to {output_file}[/green]")
    return len(flat_records)


@app.command()
def main(
    input_file: Path = typer.Option(..., "--in", help="Input JSON file with normalized hierarchy"),
    output_parquet: Path = typer.Option("data/parquet/fl_statutes_sections.parquet", "--out", help="Output Parquet file"),
    output_jsonl: Path = typer.Option("data/jsonl/fl_statutes_sections.jsonl", help="Output JSONL file"),
    include_empty: bool = typer.Option(False, help="Include records with empty text"),
    parquet_only: bool = typer.Option(False, help="Only export Parquet format"),
    jsonl_only: bool = typer.Option(False, help="Only export JSONL format")
):
    """Export normalized statutes to Parquet and JSONL formats for analytics and search."""
    
    try:
        # Load the normalized hierarchy
        console.print(f"[blue]Loading normalized hierarchy from {input_file}[/blue]")
        
        with open(input_file, 'rb') as f:
            data = orjson.loads(f.read())
        
        hierarchy = StatutesHierarchy(**data)
        console.print(f"[green]Loaded {len(hierarchy.titles)} titles[/green]")
        
        # Export to requested formats
        if not jsonl_only:
            df = export_to_parquet(hierarchy, output_parquet, include_empty)
            
            # Show sample records
            if not df.empty and len(df) > 0:
                console.print("\n[cyan]Sample records:[/cyan]")
                sample_df = df[['title_roman', 'chapter_num', 'section_code', 'label_path', 'text']].head(3)
                sample_df['text'] = sample_df['text'].str[:100] + '...'  # Truncate for display
                console.print(sample_df.to_string(index=False))
        
        if not parquet_only:
            record_count = export_to_jsonl(hierarchy, output_jsonl, include_empty)
        
        console.print(f"\n[bold green]Export completed successfully![/bold green]")
        
    except KeyboardInterrupt:
        console.print("\n[yellow]Export interrupted by user[/yellow]")
        sys.exit(1)
    except Exception as e:
        console.print(f"\n[red]Export failed: {e}[/red]")
        import traceback
        traceback.print_exc()
        sys.exit(1)


@app.command()
def analyze(
    parquet_file: Path = typer.Argument(..., help="Parquet file to analyze"),
):
    """Analyze exported Parquet file and show statistics."""
    
    try:
        console.print(f"[blue]Analyzing {parquet_file}[/blue]")
        
        df = pd.read_parquet(parquet_file)
        
        console.print(f"\n[bold green]Dataset Analysis[/bold green]")
        console.print(f"Total records: {len(df):,}")
        
        # Title distribution
        console.print(f"\n[cyan]Title Distribution:[/cyan]")
        title_counts = df['title_roman'].value_counts().head(10)
        for title, count in title_counts.items():
            console.print(f"  {title}: {count:,} records")
        
        # Chapter distribution
        console.print(f"\n[cyan]Largest Chapters:[/cyan]")
        chapter_counts = df.groupby(['title_roman', 'chapter_num']).size().nlargest(10)
        for (title, chapter), count in chapter_counts.items():
            console.print(f"  Title {title}, Chapter {chapter}: {count:,} records")
        
        # Text statistics
        console.print(f"\n[cyan]Text Statistics:[/cyan]")
        text_lengths = df['text'].str.len()
        console.print(f"  Total characters: {text_lengths.sum():,}")
        console.print(f"  Average length: {text_lengths.mean():.1f} chars")
        console.print(f"  Median length: {text_lengths.median():.0f} chars")
        console.print(f"  Max length: {text_lengths.max():,} chars")
        console.print(f"  Empty records: {(text_lengths == 0).sum():,}")
        
        # Label path depth analysis
        console.print(f"\n[cyan]Structure Depth:[/cyan]")
        depths = df['label_path'].str.count('>') + 1
        depth_counts = depths.value_counts().sort_index()
        for depth, count in depth_counts.items():
            console.print(f"  Depth {depth}: {count:,} records")
        
        console.print(f"\n[green]Analysis complete![/green]")
        
    except Exception as e:
        console.print(f"\n[red]Analysis failed: {e}[/red]")
        sys.exit(1)


if __name__ == "__main__":
    # If called with old-style arguments, redirect to main command
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == '--in':
        # Insert 'main' command before arguments
        sys.argv.insert(1, 'main')
    app()