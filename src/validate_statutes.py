"""
Validation module for Florida Statutes data.

Validates structure, generates coverage reports, and identifies potential issues
in the crawled and normalized statute data.
"""

import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple, Any, Set

import orjson
import typer
from rich.console import Console
from rich.table import Table

from schema import (
    StatutesHierarchy, NormalizedSection, ValidationReport, ValidationError,
    CoverageStats, Title, Chapter
)

console = Console()
app = typer.Typer()


class StatutesValidator:
    """Validates Florida Statutes data for completeness and structure."""
    
    def __init__(self):
        self.errors: List[ValidationError] = []
        
    def validate_hierarchy(self, hierarchy: StatutesHierarchy) -> ValidationReport:
        """Perform complete validation of the statutes hierarchy."""
        
        console.print("[bold blue]Validating Florida Statutes hierarchy...[/bold blue]")
        
        self.errors = []
        
        # Basic structure validation
        self._validate_basic_structure(hierarchy)
        
        # Title-level validation
        for title in hierarchy.titles:
            self._validate_title(title)
            
            # Chapter-level validation
            for chapter in title.chapters:
                self._validate_chapter(chapter, title.title)
                
                # Section-level validation
                for section in chapter.sections:
                    if isinstance(section, NormalizedSection):
                        self._validate_section(section, title.title, chapter.chapter)
        
        # Generate structure summary
        structure_summary = self._generate_structure_summary(hierarchy)
        
        # Create validation report
        report = ValidationReport(
            total_titles=len(hierarchy.titles),
            total_chapters=sum(len(t.chapters) for t in hierarchy.titles),
            total_sections=sum(len(c.sections) for t in hierarchy.titles for c in t.chapters),
            validation_errors=self.errors,
            structure_summary=structure_summary,
            generated_at=datetime.now(timezone.utc)
        )
        
        # Print summary
        self._print_validation_summary(report)
        
        return report
    
    def _validate_basic_structure(self, hierarchy: StatutesHierarchy) -> None:
        """Validate basic hierarchy structure."""
        
        if not hierarchy.titles:
            self._add_error("HIERARCHY", "critical", "No titles found in hierarchy")
            return
        
        if len(hierarchy.titles) < 10:
            self._add_error("HIERARCHY", "warning", f"Only {len(hierarchy.titles)} titles found (expected ~49)")
        
        # Check for expected title range
        title_romans = {t.title for t in hierarchy.titles}
        expected_titles = {"I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"}
        missing_titles = expected_titles - title_romans
        
        if missing_titles:
            self._add_error("HIERARCHY", "warning", f"Missing common titles: {', '.join(sorted(missing_titles))}")
    
    def _validate_title(self, title: Title) -> None:
        """Validate a single title."""
        
        title_id = f"Title_{title.title}"
        
        if not title.name or not title.name.strip():
            self._add_error(title_id, "error", "Title has empty name")
        
        if not title.chapters:
            self._add_error(title_id, "critical", "Title has no chapters")
        
        # Check for reasonable chapter range
        if len(title.chapters) > 200:
            self._add_error(title_id, "warning", f"Title has unusually many chapters: {len(title.chapters)}")
        
        # Check chapter number ordering
        chapter_nums = [c.chapter for c in title.chapters]
        if chapter_nums != sorted(chapter_nums):
            self._add_error(title_id, "error", "Chapters not in numerical order")
        
        # Check for duplicate chapters
        if len(chapter_nums) != len(set(chapter_nums)):
            duplicates = [num for num in set(chapter_nums) if chapter_nums.count(num) > 1]
            self._add_error(title_id, "error", f"Duplicate chapter numbers: {duplicates}")
    
    def _validate_chapter(self, chapter: Chapter, title_roman: str) -> None:
        """Validate a single chapter."""
        
        chapter_id = f"Title_{title_roman}_Chapter_{chapter.chapter}"
        
        if not chapter.name or not chapter.name.strip():
            self._add_error(chapter_id, "error", "Chapter has empty name")
        
        if not chapter.sections and not chapter.parts:
            self._add_error(chapter_id, "critical", "Chapter has no sections or parts")
        
        # Check section numbering patterns
        section_codes = []
        for section in chapter.sections:
            if hasattr(section, 'section'):
                section_codes.append(section.section)
        
        # Validate section code format
        for section_code in section_codes:
            if not section_code.startswith(f"{chapter.chapter}."):
                self._add_error(chapter_id, "error", f"Section {section_code} doesn't match chapter {chapter.chapter}")
        
        # Check for reasonable section count
        if len(chapter.sections) > 1000:
            self._add_error(chapter_id, "warning", f"Chapter has unusually many sections: {len(chapter.sections)}")
    
    def _validate_section(self, section: NormalizedSection, title_roman: str, chapter_num: int) -> None:
        """Validate a single normalized section."""
        
        section_id = f"Title_{title_roman}_Chapter_{chapter_num}_Section_{section.section}"
        
        # Basic field validation
        if not section.name or not section.name.strip():
            self._add_error(section_id, "warning", "Section has empty name")
        
        if not section.text.subsections:
            self._add_error(section_id, "error", "Section has no subsections")
            return
        
        # Validate citation format
        expected_citation = f"Fla. Stat. § {section.section} (2024)"
        if section.citation != expected_citation:
            self._add_error(section_id, "warning", f"Citation format mismatch: got '{section.citation}', expected '{expected_citation}'")
        
        # Validate subsection structure
        for i, subsection in enumerate(section.text.subsections):
            subsection_path = f"{section_id}_Sub_{i}"
            self._validate_subsection(subsection, subsection_path, level=0)
        
        # Check for suspiciously flat structures
        total_text_length = sum(len(sub.text) for sub in section.text.subsections)
        if len(section.text.subsections) == 1 and total_text_length > 500:
            self._add_error(section_id, "warning", "Section may need better structure parsing (single long subsection)")
        
        # Check section depth
        max_depth = max(self._get_subsection_depth(sub) for sub in section.text.subsections)
        if max_depth > 5:
            self._add_error(section_id, "warning", f"Section has unusual depth: {max_depth} levels")
    
    def _validate_subsection(self, subsection: Any, path: str, level: int) -> None:
        """Validate a subsection and its nested structure."""
        
        # Check label format based on level
        if level == 0:  # Top level - should be numeric
            if not (subsection.label.isdigit() or subsection.label == "0"):
                self._add_error(path, "error", f"Invalid top-level label '{subsection.label}' (should be numeric)")
        elif level == 1:  # Second level - should be single letter
            if len(subsection.label) != 1 or not subsection.label.islower():
                self._add_error(path, "error", f"Invalid second-level label '{subsection.label}' (should be lowercase letter)")
        elif level == 2:  # Third level - should be roman numeral
            roman_numerals = {'i', 'ii', 'iii', 'iv', 'v', 'vi', 'vii', 'viii', 'ix', 'x'}
            if subsection.label not in roman_numerals:
                self._add_error(path, "error", f"Invalid third-level label '{subsection.label}' (should be roman numeral)")
        
        # Check for empty content at leaf nodes
        if not subsection.subsections and not subsection.text.strip():
            self._add_error(path, "error", "Empty leaf subsection")
        
        # Check for excessively long text without sub-structure
        if not subsection.subsections and len(subsection.text) > 1000:
            self._add_error(path, "warning", f"Very long subsection without sub-structure ({len(subsection.text)} chars)")
        
        # Recursively validate nested subsections
        for i, sub in enumerate(subsection.subsections):
            sub_path = f"{path}_({subsection.label})_Sub_{i}"
            self._validate_subsection(sub, sub_path, level + 1)
        
        # Check ordering of sibling subsections
        if len(subsection.subsections) > 1:
            self._check_subsection_ordering(subsection.subsections, path, level + 1)
    
    def _check_subsection_ordering(self, subsections: List[Any], path: str, level: int) -> None:
        """Check if subsections are in proper order."""
        
        labels = [sub.label for sub in subsections]
        
        if level == 0:  # Numeric ordering
            try:
                numeric_labels = [int(label) if label.isdigit() else 0 for label in labels]
                if numeric_labels != sorted(numeric_labels):
                    self._add_error(path, "error", f"Numeric subsections out of order: {labels}")
            except ValueError:
                pass
        elif level == 1:  # Alphabetic ordering
            if labels != sorted(labels):
                self._add_error(path, "error", f"Alphabetic subsections out of order: {labels}")
        elif level == 2:  # Roman numeral ordering
            roman_order = {'i': 1, 'ii': 2, 'iii': 3, 'iv': 4, 'v': 5, 'vi': 6, 'vii': 7, 'viii': 8, 'ix': 9, 'x': 10}
            try:
                numeric_order = [roman_order.get(label, 0) for label in labels]
                if numeric_order != sorted(numeric_order):
                    self._add_error(path, "error", f"Roman subsections out of order: {labels}")
            except (ValueError, KeyError):
                pass
    
    def _get_subsection_depth(self, subsection: Any) -> int:
        """Calculate the maximum depth of a subsection tree."""
        
        if not subsection.subsections:
            return 1
        
        return 1 + max(self._get_subsection_depth(sub) for sub in subsection.subsections)
    
    def _generate_structure_summary(self, hierarchy: StatutesHierarchy) -> Dict[str, Any]:
        """Generate summary statistics about the structure."""
        
        summary = {
            "title_count": len(hierarchy.titles),
            "chapter_count": 0,
            "section_count": 0,
            "subsection_count": 0,
            "max_depth": 0,
            "titles": {},
            "depth_distribution": {1: 0, 2: 0, 3: 0, 4: 0, "5+": 0}
        }
        
        for title in hierarchy.titles:
            title_stats = {
                "chapters": len(title.chapters),
                "sections": 0,
                "subsections": 0
            }
            
            summary["chapter_count"] += len(title.chapters)
            
            for chapter in title.chapters:
                title_stats["sections"] += len(chapter.sections)
                summary["section_count"] += len(chapter.sections)
                
                for section in chapter.sections:
                    if isinstance(section, NormalizedSection):
                        for subsection in section.text.subsections:
                            count, depth = self._count_subsections_recursive(subsection)
                            title_stats["subsections"] += count
                            summary["subsection_count"] += count
                            summary["max_depth"] = max(summary["max_depth"], depth)
                            
                            # Update depth distribution
                            if depth <= 4:
                                summary["depth_distribution"][depth] += 1
                            else:
                                summary["depth_distribution"]["5+"] += 1
            
            summary["titles"][title.title] = title_stats
        
        return summary
    
    def _count_subsections_recursive(self, subsection: Any) -> Tuple[int, int]:
        """Count subsections recursively and return count and max depth."""
        
        count = 1
        max_depth = 1
        
        for sub in subsection.subsections:
            sub_count, sub_depth = self._count_subsections_recursive(sub)
            count += sub_count
            max_depth = max(max_depth, sub_depth + 1)
        
        return count, max_depth
    
    def _add_error(self, section_id: str, severity: str, message: str) -> None:
        """Add a validation error."""
        
        error_types = {
            "critical": "CRITICAL",
            "error": "ERROR", 
            "warning": "WARNING"
        }
        
        self.errors.append(ValidationError(
            section_id=section_id,
            error_type=error_types.get(severity, "ERROR"),
            message=message,
            severity=severity
        ))
    
    def _print_validation_summary(self, report: ValidationReport) -> None:
        """Print validation summary to console."""
        
        # Main statistics
        table = Table(title="Validation Summary")
        table.add_column("Metric", style="cyan")
        table.add_column("Count", style="green")
        
        table.add_row("Total Titles", str(report.total_titles))
        table.add_row("Total Chapters", str(report.total_chapters))
        table.add_row("Total Sections", str(report.total_sections))
        table.add_row("Total Subsections", str(report.structure_summary.get("subsection_count", 0)))
        table.add_row("Maximum Depth", str(report.structure_summary.get("max_depth", 0)))
        
        console.print(table)
        
        # Error summary
        if report.validation_errors:
            error_table = Table(title="Validation Errors")
            error_table.add_column("Severity", style="red")
            error_table.add_column("Count", style="yellow")
            
            error_counts = {"critical": 0, "error": 0, "warning": 0}
            for error in report.validation_errors:
                error_counts[error.severity] += 1
            
            for severity, count in error_counts.items():
                if count > 0:
                    error_table.add_row(severity.upper(), str(count))
            
            console.print(error_table)
            console.print(f"[yellow]Error rate: {report.error_rate:.2f}%[/yellow]")
        else:
            console.print("[bold green]✓ No validation errors found![/bold green]")


def generate_coverage_report(hierarchy: StatutesHierarchy) -> CoverageStats:
    """Generate coverage statistics for the crawled data."""
    
    console.print("[bold blue]Generating coverage report...[/bold blue]")
    
    title_stats = {}
    total_chapters = 0
    total_sections = 0
    missing_titles = []
    zero_section_chapters = []
    
    # Expected titles (I through XLIX)
    expected_titles = set(f"{'I' * i}" for i in range(1, 50))  # Simplified, should use proper Roman conversion
    expected_titles.update(["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X",
                           "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX"])
    
    found_titles = set()
    
    for title in hierarchy.titles:
        found_titles.add(title.title)
        
        chapter_count = len(title.chapters)
        section_count = sum(len(c.sections) for c in title.chapters)
        
        title_stats[title.title] = {
            "name": title.name,
            "chapters": chapter_count,
            "sections": section_count
        }
        
        total_chapters += chapter_count
        total_sections += section_count
        
        # Find chapters with no sections
        for chapter in title.chapters:
            if not chapter.sections:
                zero_section_chapters.append(f"Title {title.title}, Chapter {chapter.chapter}")
    
    # Find missing titles (simplified check)
    basic_expected = {"I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"}
    missing_titles = list(basic_expected - found_titles)
    
    return CoverageStats(
        title_stats=title_stats,
        total_titles=len(hierarchy.titles),
        total_chapters=total_chapters,
        total_sections=total_sections,
        missing_titles=missing_titles,
        zero_section_chapters=zero_section_chapters,
        generated_at=datetime.now(timezone.utc)
    )


@app.command()
def main(
    input_file: Path = typer.Argument(..., help="Input JSON file with normalized hierarchy"),
    output_dir: Path = typer.Option("data/reports", help="Output directory for reports"),
    verbose: bool = typer.Option(False, help="Show detailed error messages"),
    fail_on_critical: bool = typer.Option(True, help="Exit with error code if critical errors found"),
    max_error_rate: float = typer.Option(2.0, help="Maximum acceptable error rate percentage")
):
    """Validate normalized Florida Statutes data and generate reports."""
    
    try:
        # Load the hierarchy
        console.print(f"[blue]Loading hierarchy from {input_file}[/blue]")
        
        with open(input_file, 'rb') as f:
            data = orjson.loads(f.read())
        
        hierarchy = StatutesHierarchy(**data)
        console.print(f"[green]Loaded {len(hierarchy.titles)} titles[/green]")
        
        # Create output directory
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Run validation
        validator = StatutesValidator()
        report = validator.validate_hierarchy(hierarchy)
        
        # Generate coverage report
        coverage = generate_coverage_report(hierarchy)
        
        # Save validation report
        validation_file = output_dir / "validation.json"
        with open(validation_file, 'wb') as f:
            f.write(orjson.dumps(
                report.model_dump(),
                option=orjson.OPT_INDENT_2
            ))
        
        # Save coverage report
        coverage_file = output_dir / "coverage.json"
        with open(coverage_file, 'wb') as f:
            f.write(orjson.dumps(
                coverage.model_dump(),
                option=orjson.OPT_INDENT_2
            ))
        
        # Generate markdown coverage report
        markdown_report = _generate_markdown_report(coverage, report)
        markdown_file = output_dir / "coverage.md"
        markdown_file.write_text(markdown_report)
        
        console.print(f"[green]Reports saved to {output_dir}/[/green]")
        
        # Print detailed errors if requested
        if verbose and report.validation_errors:
            console.print("\n[bold red]Detailed Validation Errors:[/bold red]")
            for error in report.validation_errors:
                color = {"critical": "red", "error": "yellow", "warning": "dim yellow"}.get(error.severity, "white")
                console.print(f"[{color}]{error.severity.upper()}: {error.section_id}: {error.message}[/{color}]")
        
        # Check exit conditions
        exit_code = 0
        
        if fail_on_critical and report.critical_errors:
            console.print(f"[red]Found {len(report.critical_errors)} critical errors - exiting with error code[/red]")
            exit_code = 1
        
        if report.error_rate > max_error_rate:
            console.print(f"[red]Error rate {report.error_rate:.2f}% exceeds maximum {max_error_rate}% - exiting with error code[/red]")
            exit_code = 1
        
        # Print final summary
        if exit_code == 0:
            console.print("[bold green]✓ Validation passed all checks[/bold green]")
        else:
            console.print("[bold red]✗ Validation failed - check errors above[/bold red]")
        
        sys.exit(exit_code)
        
    except KeyboardInterrupt:
        console.print("\n[yellow]Validation interrupted by user[/yellow]")
        sys.exit(1)
    except Exception as e:
        console.print(f"\n[red]Validation failed: {e}[/red]")
        sys.exit(1)


def _generate_markdown_report(coverage: CoverageStats, validation: ValidationReport) -> str:
    """Generate a markdown coverage and validation report."""
    
    report = f"""# Florida Statutes Coverage Report

Generated: {coverage.generated_at.strftime('%Y-%m-%d %H:%M:%S UTC')}

## Summary Statistics

| Metric | Count |
|--------|-------|
| Total Titles | {coverage.total_titles} |
| Total Chapters | {coverage.total_chapters} |
| Total Sections | {coverage.total_sections} |
| Validation Errors | {len(validation.validation_errors)} |
| Error Rate | {validation.error_rate:.2f}% |

## Title Coverage

| Title | Name | Chapters | Sections |
|-------|------|----------|----------|
"""
    
    for title_roman, stats in sorted(coverage.title_stats.items()):
        report += f"| {title_roman} | {stats['name']} | {stats['chapters']} | {stats['sections']} |\n"
    
    if coverage.missing_titles:
        report += f"\n## Missing Titles\n\n"
        for title in coverage.missing_titles:
            report += f"- {title}\n"
    
    if coverage.zero_section_chapters:
        report += f"\n## Chapters with No Sections\n\n"
        for chapter in coverage.zero_section_chapters:
            report += f"- {chapter}\n"
    
    if validation.validation_errors:
        report += f"\n## Validation Issues\n\n"
        
        error_counts = {"critical": 0, "error": 0, "warning": 0}
        for error in validation.validation_errors:
            error_counts[error.severity] += 1
        
        for severity, count in error_counts.items():
            if count > 0:
                report += f"- {severity.upper()}: {count}\n"
    
    report += f"\n## Structure Summary\n\n"
    summary = validation.structure_summary
    report += f"- Maximum Depth: {summary.get('max_depth', 0)} levels\n"
    report += f"- Total Subsections: {summary.get('subsection_count', 0)}\n"
    
    depth_dist = summary.get('depth_distribution', {})
    if depth_dist:
        report += f"\n### Depth Distribution\n\n"
        for depth, count in depth_dist.items():
            if count > 0:
                report += f"- {depth} levels: {count} sections\n"
    
    return report


if __name__ == "__main__":
    app()