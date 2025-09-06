"""
Command-line search interface for Florida Statutes.

Provides interactive search with filters, formatting options, and result management.
"""

import sys
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text

from build_index import IndexLoader

console = Console()
app = typer.Typer()


class SearchInterface:
    """Interactive search interface for Florida Statutes."""
    
    def __init__(self, index_dir: Path):
        self.index_dir = index_dir
        self.loader: Optional[IndexLoader] = None
        self.last_results: List[Tuple[float, Dict[str, Any]]] = []
    
    def initialize(self):
        """Load the search index."""
        console.print(f"[blue]Initializing search interface...[/blue]")
        
        self.loader = IndexLoader(self.index_dir)
        self.loader.load()
        
        console.print(f"[green]Search interface ready with {len(self.loader.documents)} documents[/green]")
    
    def search(
        self, 
        query: str, 
        k: int = 10,
        title_filter: Optional[str] = None,
        chapter_filter: Optional[int] = None,
        min_score: float = 0.0
    ) -> List[Tuple[float, Dict[str, Any]]]:
        """Perform search with optional filters."""
        
        if not self.loader:
            raise ValueError("Search interface not initialized")
        
        # Perform basic search
        results = self.loader.search(query, k=max(k * 3, 50))  # Get more results for filtering
        
        # Apply filters
        filtered_results = []
        
        for score, doc in results:
            # Skip if score too low
            if score < min_score:
                continue
            
            # Apply title filter
            if title_filter and doc['title_roman'].upper() != title_filter.upper():
                continue
            
            # Apply chapter filter  
            if chapter_filter is not None and doc['chapter_num'] != chapter_filter:
                continue
            
            filtered_results.append((score, doc))
        
        # Return top k filtered results
        self.last_results = filtered_results[:k]
        return self.last_results
    
    def format_results(
        self, 
        results: List[Tuple[float, Dict[str, Any]]],
        format_type: str = "table",
        show_text: bool = True,
        max_text_length: int = 200
    ) -> str:
        """Format search results for display."""
        
        if format_type == "json":
            import orjson
            formatted_results = []
            for score, doc in results:
                result = {
                    "score": score,
                    "citation": doc["citation"],
                    "title": doc["title_roman"],
                    "chapter": doc["chapter_num"], 
                    "section": doc["section_code"],
                    "path": doc["label_path"],
                    "url": doc["source_url"]
                }
                if show_text:
                    text = doc["text"]
                    if len(text) > max_text_length:
                        text = text[:max_text_length] + "..."
                    result["text"] = text
                
                formatted_results.append(result)
            
            return orjson.dumps(formatted_results, option=orjson.OPT_INDENT_2).decode()
        
        elif format_type == "table":
            if not results:
                return "No results found."
            
            table = Table(title=f"Search Results ({len(results)} found)")
            table.add_column("#", style="cyan", width=3)
            table.add_column("Score", style="green", width=6)
            table.add_column("Citation", style="blue")
            table.add_column("Path", style="yellow")
            
            if show_text:
                table.add_column("Text Preview", style="white")
            
            for i, (score, doc) in enumerate(results, 1):
                row = [
                    str(i),
                    f"{score:.3f}",
                    doc["citation"],
                    doc["label_path"]
                ]
                
                if show_text:
                    text = doc["text"]
                    if len(text) > max_text_length:
                        text = text[:max_text_length] + "..."
                    row.append(text)
                
                table.add_row(*row)
            
            return table
        
        elif format_type == "detail":
            if not results:
                return "No results found."
            
            output = []
            for i, (score, doc) in enumerate(results, 1):
                panel_content = []
                panel_content.append(f"[bold]Citation:[/bold] {doc['citation']}")
                panel_content.append(f"[bold]Path:[/bold] {doc['label_path']}")
                panel_content.append(f"[bold]URL:[/bold] {doc['source_url']}")
                panel_content.append(f"[bold]Score:[/bold] {score:.3f}")
                
                if show_text:
                    text = doc["text"]
                    if len(text) > max_text_length:
                        text = text[:max_text_length] + "..."
                    panel_content.append(f"\n[bold]Text:[/bold]\n{text}")
                
                panel = Panel(
                    "\n".join(panel_content),
                    title=f"Result {i}",
                    border_style="blue"
                )
                output.append(panel)
            
            return output
        
        else:
            raise ValueError(f"Unknown format type: {format_type}")
    
    def get_document_by_id(self, doc_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific document by ID."""
        
        if not self.loader:
            return None
        
        for doc in self.loader.documents:
            if doc["id"] == doc_id:
                return doc
        
        return None
    
    def suggest_queries(self, base_query: str) -> List[str]:
        """Suggest related queries."""
        
        # Simple query suggestions based on common legal terms
        suggestions = []
        
        query_lower = base_query.lower()
        
        # Add common legal modifiers
        if "election" in query_lower:
            suggestions.extend([
                f"{base_query} officer",
                f"{base_query} supervision", 
                f"{base_query} duties",
                f"{base_query} requirements"
            ])
        
        if "voter" in query_lower:
            suggestions.extend([
                f"{base_query} registration",
                f"{base_query} eligibility",
                f"{base_query} requirements"
            ])
        
        if "campaign" in query_lower:
            suggestions.extend([
                f"{base_query} finance",
                f"{base_query} reporting",
                f"{base_query} contribution"
            ])
        
        # Add broader/narrower terms
        if len(query_lower.split()) > 1:
            suggestions.append(query_lower.split()[0])  # First word only
        
        return suggestions[:5]  # Limit suggestions


@app.command()
def query(
    search_query: str = typer.Argument(..., help="Search query text"),
    index_dir: Path = typer.Option("data/faiss", help="Index directory"), 
    k: int = typer.Option(10, help="Number of results to return"),
    filter: Optional[str] = typer.Option(None, help="Filter string (e.g., 'title=IX' or 'chapter=97')"),
    format: str = typer.Option("table", help="Output format: table, json, detail"),
    min_score: float = typer.Option(0.0, help="Minimum similarity score"),
    show_text: bool = typer.Option(True, help="Include text preview in results"),
    max_text: int = typer.Option(200, help="Maximum text length for preview"),
    source: str = typer.Option("both", help="Search source: statutes, opinions, or both")
):
    """Search Florida Statutes for relevant sections."""
    
    try:
        # Initialize search interface
        interface = SearchInterface(index_dir)
        interface.initialize()
        
        # Parse filter string
        filter_title = None
        filter_chapter = None
        
        if filter:
            if filter.startswith("title="):
                filter_title = filter.split("=", 1)[1]
            elif filter.startswith("chapter="):
                try:
                    filter_chapter = int(filter.split("=", 1)[1])
                except ValueError:
                    console.print(f"[red]Invalid chapter filter: {filter}[/red]")
                    sys.exit(1)
            else:
                console.print(f"[red]Invalid filter format: {filter}. Use 'title=IX' or 'chapter=97'[/red]")
                sys.exit(1)
        
        # Perform search
        console.print(f"[blue]Searching for:[/blue] '{search_query}'")
        
        if filter_title or filter_chapter or min_score > 0:
            filters_desc = []
            if filter_title:
                filters_desc.append(f"title={filter_title}")
            if filter_chapter:
                filters_desc.append(f"chapter={filter_chapter}")
            if min_score > 0:
                filters_desc.append(f"min_score={min_score}")
            console.print(f"[yellow]Filters:[/yellow] {', '.join(filters_desc)}")
        
        # Search based on source parameter
        results = []
        
        if source.lower() in ("statutes", "both"):
            # Search statutes
            statute_results = interface.search(
                search_query, 
                k=k,
                title_filter=filter_title,
                chapter_filter=filter_chapter,
                min_score=min_score
            )
            results.extend(statute_results)
        
        # Opinions search (standalone or fusion)
        if source.lower() in ("opinions", "both"):
            try:
                from opinions_search import search_opinions
                console.print(f"[dim]Adding opinions search...[/dim]")
                
                op_hits = search_opinions(search_query, k=k)
                
                for h in op_hits:
                    # Adapt to common render shape (include source URL if present)
                    opinion_doc = {
                        "id": h["id"],
                        "citation": h.get("citation", "Opinion"),
                        "title_roman": "OP",
                        "chapter_num": 0,
                        "section_code": h.get("field_type", ""),
                        "label_path": f"[{h.get('field_type', '')}]",
                        "source_url": h.get("source_url", "#"),
                        "text": h.get("text", ""),
                        "title_name": "Florida Appellate Opinions",
                        "chapter_name": "Opinions",
                        "section_name": h.get("citation", "Opinion")[:50]
                    }
                    results.append((h["score"] * 1.1, opinion_doc))
                
            except Exception as e:
                console.print(f"[dim]Opinions search error: {e}[/dim]")
        
        # Sort and limit results
        results.sort(key=lambda x: x[0], reverse=True)
        results = results[:k]
        
        # Format and display results
        if format == "json":
            output = interface.format_results(results, format, show_text, max_text)
            console.print(output)
        elif format == "detail":
            output = interface.format_results(results, format, show_text, max_text)
            for panel in output:
                console.print(panel)
                console.print()
        else:  # table
            table = interface.format_results(results, format, show_text, max_text)
            console.print(table)
            
            # Show provenance for opinion results
            opinion_results = [(score, doc) for score, doc in results if doc.get('source_url')]
            if opinion_results:
                console.print("\n[dim]Source URLs:[/dim]")
                for score, doc in opinion_results[:5]:  # Limit to first 5
                    url = doc.get('source_url', '')
                    if url:
                        console.print(f"  • {doc.get('citation', doc.get('id', ''))} → [link]{url}[/link]")
        
        # Show query suggestions if few results
        if len(results) < 3:
            suggestions = interface.suggest_queries(search_query)
            if suggestions:
                console.print(f"\n[dim]Try these related queries:[/dim]")
                for suggestion in suggestions:
                    console.print(f"  • {suggestion}")
        
    except FileNotFoundError:
        console.print(f"[red]Index not found at {index_dir}. Run 'python src/build_index.py build' first.[/red]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]Search failed: {e}[/red]")
        sys.exit(1)


@app.command()
def section(
    section_id: str = typer.Argument(..., help="Section ID (e.g., 'IX_97_97.012_(1)')"),
    index_dir: Path = typer.Option("data/faiss", help="Index directory"),
    show_context: bool = typer.Option(True, help="Show related sections")
):
    """Get details for a specific section by ID."""
    
    try:
        # Initialize search interface
        interface = SearchInterface(index_dir)
        interface.initialize()
        
        # Get the document
        doc = interface.get_document_by_id(section_id)
        
        if not doc:
            console.print(f"[red]Section '{section_id}' not found.[/red]")
            return
        
        # Display section details
        console.print(Panel(
            f"[bold]Citation:[/bold] {doc['citation']}\n"
            f"[bold]Title:[/bold] {doc['title_roman']} - {doc['title_name']}\n"
            f"[bold]Chapter:[/bold] {doc['chapter_num']} - {doc['chapter_name']}\n"
            f"[bold]Section:[/bold] {doc['section_code']} - {doc['section_name']}\n"
            f"[bold]Path:[/bold] {doc['label_path']}\n"
            f"[bold]URL:[/bold] {doc['source_url']}\n\n"
            f"[bold]Text:[/bold]\n{doc['text']}",
            title=f"Section Details: {section_id}",
            border_style="blue"
        ))
        
        # Show related sections if requested
        if show_context:
            console.print("\n[blue]Finding related sections...[/blue]")
            
            # Search for related content using the section text
            related_results = interface.search(doc['text'][:500], k=5)
            
            # Filter out the current section
            related_results = [
                (score, related_doc) for score, related_doc in related_results
                if related_doc['id'] != section_id
            ]
            
            if related_results:
                console.print("\n[cyan]Related sections:[/cyan]")
                for i, (score, related_doc) in enumerate(related_results[:3], 1):
                    console.print(
                        f"{i}. {related_doc['citation']} (score: {score:.3f})\n"
                        f"   {related_doc['label_path']}\n"
                        f"   {related_doc['text'][:150]}...\n"
                    )
        
    except Exception as e:
        console.print(f"[red]Section lookup failed: {e}[/red]")
        sys.exit(1)


@app.command()
def interactive(
    index_dir: Path = typer.Option("data/faiss", help="Index directory")
):
    """Start interactive search session."""
    
    try:
        # Initialize search interface
        interface = SearchInterface(index_dir)
        interface.initialize()
        
        console.print(Panel(
            "[bold]Florida Statutes Interactive Search[/bold]\n\n"
            "Commands:\n"
            "  • Type a query to search\n"
            "  • 'help' - Show this help\n"
            "  • 'stats' - Show index statistics\n"
            "  • 'quit' or 'exit' - Exit\n\n"
            "Search modifiers:\n"
            "  • Add 'title:IX' to filter by title\n"
            "  • Add 'chapter:97' to filter by chapter",
            border_style="green"
        ))
        
        while True:
            try:
                query_input = typer.prompt("\n🔍 Search", default="").strip()
                
                if not query_input:
                    continue
                    
                if query_input.lower() in ['quit', 'exit', 'q']:
                    break
                elif query_input.lower() == 'help':
                    console.print(Panel(
                        "Search examples:\n"
                        "  • secretary of state duties\n"
                        "  • voter registration requirements\n"
                        "  • campaign finance disclosure\n"
                        "  • election supervision title:IX\n"
                        "  • voting procedures chapter:101",
                        title="Search Help"
                    ))
                    continue
                elif query_input.lower() == 'stats':
                    console.print(f"Index contains {len(interface.loader.documents)} documents")
                    continue
                
                # Parse modifiers
                title_filter = None
                chapter_filter = None
                
                if 'title:' in query_input:
                    parts = query_input.split('title:')
                    query_input = parts[0].strip()
                    title_filter = parts[1].split()[0].strip()
                
                if 'chapter:' in query_input:
                    parts = query_input.split('chapter:')
                    query_input = parts[0].strip()
                    try:
                        chapter_filter = int(parts[1].split()[0].strip())
                    except ValueError:
                        console.print("[yellow]Invalid chapter number[/yellow]")
                        continue
                
                # Perform search
                results = interface.search(
                    query_input, 
                    k=5,
                    title_filter=title_filter,
                    chapter_filter=chapter_filter
                )
                
                # Display results
                if results:
                    table = interface.format_results(results, "table", True, 150)
                    console.print(table)
                else:
                    console.print("[yellow]No results found.[/yellow]")
                    suggestions = interface.suggest_queries(query_input)
                    if suggestions:
                        console.print("Try: " + ", ".join(suggestions))
                
            except KeyboardInterrupt:
                break
            except Exception as e:
                console.print(f"[red]Error: {e}[/red]")
        
        console.print("\n[blue]Goodbye![/blue]")
        
    except Exception as e:
        console.print(f"[red]Interactive search failed: {e}[/red]")
        sys.exit(1)


@app.command()
def benchmark(
    index_dir: Path = typer.Option("data/faiss", help="Index directory"),
    num_queries: int = typer.Option(100, help="Number of test queries")
):
    """Benchmark search performance."""
    
    import time
    import random
    
    try:
        # Initialize search interface
        interface = SearchInterface(index_dir)
        interface.initialize()
        
        console.print(f"[blue]Running search benchmark with {num_queries} queries...[/blue]")
        
        # Generate test queries
        test_terms = [
            "election", "voter", "campaign", "secretary", "registration", "duties",
            "requirements", "officer", "supervision", "reporting", "finance",
            "qualification", "ballot", "candidate", "poll", "voting", "recount"
        ]
        
        test_queries = []
        for _ in range(num_queries):
            # Generate 1-3 word queries
            num_words = random.randint(1, 3)
            query = " ".join(random.sample(test_terms, num_words))
            test_queries.append(query)
        
        # Run benchmark
        times = []
        total_results = 0
        
        for i, query in enumerate(test_queries):
            start_time = time.time()
            results = interface.search(query, k=10)
            end_time = time.time()
            
            query_time = (end_time - start_time) * 1000  # Convert to ms
            times.append(query_time)
            total_results += len(results)
            
            if (i + 1) % 20 == 0:
                console.print(f"  Completed {i + 1}/{num_queries} queries")
        
        # Calculate statistics
        avg_time = sum(times) / len(times)
        median_time = sorted(times)[len(times) // 2]
        p95_time = sorted(times)[int(len(times) * 0.95)]
        max_time = max(times)
        min_time = min(times)
        
        # Display results
        console.print(f"\n[bold green]Benchmark Results[/bold green]")
        console.print(f"Queries: {num_queries}")
        console.print(f"Total results: {total_results}")
        console.print(f"Avg results per query: {total_results/num_queries:.1f}")
        console.print(f"\n[cyan]Response Times (ms):[/cyan]")
        console.print(f"  Average: {avg_time:.1f}ms")
        console.print(f"  Median: {median_time:.1f}ms")
        console.print(f"  95th percentile: {p95_time:.1f}ms")
        console.print(f"  Max: {max_time:.1f}ms")
        console.print(f"  Min: {min_time:.1f}ms")
        
        # Performance assessment
        if median_time < 150:
            console.print(f"\n[green]✓ Performance: Excellent (median < 150ms)[/green]")
        elif median_time < 300:
            console.print(f"\n[yellow]⚠ Performance: Good (median < 300ms)[/yellow]")
        else:
            console.print(f"\n[red]✗ Performance: Needs improvement (median > 300ms)[/red]")
        
    except Exception as e:
        console.print(f"[red]Benchmark failed: {e}[/red]")
        sys.exit(1)


if __name__ == "__main__":
    app()