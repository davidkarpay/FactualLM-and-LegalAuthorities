#!/usr/bin/env python3
"""
Smoke tests for opinions pipeline using gold evaluation dataset.
"""

import json
import yaml
from pathlib import Path
from typing import Dict, List, Any
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

console = Console()

def load_gold_dataset() -> Dict[str, Any]:
    """Load the gold evaluation dataset."""
    gold_path = Path("data/opinions/eval/opinions_gold.yml")
    
    if not gold_path.exists():
        raise FileNotFoundError(f"Gold dataset not found at {gold_path}")
    
    with open(gold_path) as f:
        return yaml.safe_load(f)

def test_opinions_search(query: str, min_results: int = 2) -> List[Dict]:
    """Test opinions search functionality."""
    try:
        from opinions_search import search_opinions
        return search_opinions(query, k=min_results * 2)  # Get extra for testing
    except ImportError:
        console.print("[red]Opinions search not available - no index found[/red]")
        return []
    except Exception as e:
        console.print(f"[red]Opinions search error: {e}[/red]")
        return []

def evaluate_query(test_case: Dict[str, Any]) -> Dict[str, Any]:
    """Evaluate a single test query."""
    query = test_case['query']
    expected_fields = test_case.get('expected_fields', [])
    expected_sources = test_case.get('expected_sources', [])
    min_results = test_case.get('min_results', 2)
    
    # Search opinions
    results = test_opinions_search(query, min_results)
    
    # Analyze results
    found_fields = set()
    found_sources = set()
    
    for result in results:
        field_type = result.get('field_type', 'unknown')
        found_fields.add(field_type)
        
        source_type = result.get('metadata', {}).get('source_type', 'unknown')
        found_sources.add(source_type)
    
    # Calculate scores
    field_coverage = len(found_fields.intersection(expected_fields)) / max(len(expected_fields), 1)
    source_coverage = len(found_sources.intersection(expected_sources)) / max(len(expected_sources), 1)
    result_count_score = 1.0 if len(results) >= min_results else len(results) / min_results
    
    # Overall score (0-10)
    score = (field_coverage + source_coverage + result_count_score) / 3 * 10
    
    return {
        'query': query,
        'description': test_case.get('description', ''),
        'results_found': len(results),
        'min_expected': min_results,
        'found_fields': list(found_fields),
        'expected_fields': expected_fields,
        'found_sources': list(found_sources), 
        'expected_sources': expected_sources,
        'field_coverage': field_coverage,
        'source_coverage': source_coverage,
        'result_count_score': result_count_score,
        'score': score,
        'success': score >= 7.0,  # Good threshold
        'results': results[:3]  # Top 3 for inspection
    }

def run_smoke_tests() -> Dict[str, Any]:
    """Run all smoke tests."""
    console.print("[bold blue]Running Opinions Pipeline Smoke Tests[/bold blue]\n")
    
    # Load test dataset
    try:
        gold_data = load_gold_dataset()
    except FileNotFoundError as e:
        console.print(f"[red]{e}[/red]")
        return {'error': str(e)}
    
    test_queries = gold_data['test_queries']
    
    # Run tests
    results = []
    passed = 0
    
    for i, test_case in enumerate(test_queries, 1):
        console.print(f"[cyan]Test {i}/{len(test_queries)}:[/cyan] {test_case['query'][:60]}...")
        
        result = evaluate_query(test_case)
        results.append(result)
        
        if result['success']:
            passed += 1
            status = "[green]PASS[/green]"
        else:
            status = "[red]FAIL[/red]"
        
        console.print(f"  {status} Score: {result['score']:.1f}/10 ({result['results_found']} results)")
    
    # Calculate overall stats
    avg_score = sum(r['score'] for r in results) / len(results)
    pass_rate = passed / len(results)
    
    summary = {
        'total_tests': len(test_queries),
        'passed': passed,
        'failed': len(test_queries) - passed,
        'pass_rate': pass_rate,
        'avg_score': avg_score,
        'results': results
    }
    
    return summary

def generate_report(summary: Dict[str, Any]) -> None:
    """Generate detailed test report."""
    if 'error' in summary:
        return
    
    console.print(f"\n[bold green]Test Summary[/bold green]")
    console.print(f"Tests: {summary['passed']}/{summary['total_tests']} passed ({summary['pass_rate']:.1%})")
    console.print(f"Average Score: {summary['avg_score']:.1f}/10")
    
    # Status assessment
    if summary['pass_rate'] >= 0.8:
        status = "[green]EXCELLENT[/green]"
    elif summary['pass_rate'] >= 0.6:
        status = "[yellow]GOOD[/yellow]"
    elif summary['pass_rate'] >= 0.4:
        status = "[orange]FAIR[/orange]"
    else:
        status = "[red]POOR[/red]"
    
    console.print(f"Pipeline Status: {status}")
    
    # Detailed results table
    console.print(f"\n[bold blue]Detailed Results[/bold blue]")
    
    table = Table()
    table.add_column("Test", width=4)
    table.add_column("Score", width=6)
    table.add_column("Results", width=7)
    table.add_column("Fields", width=15)
    table.add_column("Sources", width=15)
    table.add_column("Query", width=40)
    
    for i, result in enumerate(summary['results'], 1):
        fields_str = ", ".join(result['found_fields'][:3])
        sources_str = ", ".join(result['found_sources'])
        query_str = result['query'][:37] + "..." if len(result['query']) > 40 else result['query']
        
        status_icon = "✓" if result['success'] else "✗"
        score_color = "green" if result['score'] >= 7 else "yellow" if result['score'] >= 4 else "red"
        
        table.add_row(
            f"{status_icon} {i}",
            f"[{score_color}]{result['score']:.1f}[/{score_color}]",
            f"{result['results_found']}/{result['min_expected']}",
            fields_str,
            sources_str,
            query_str
        )
    
    console.print(table)
    
    # Show failing tests
    failing_tests = [r for r in summary['results'] if not r['success']]
    if failing_tests:
        console.print(f"\n[red]Failing Tests ({len(failing_tests)}):[/red]")
        for result in failing_tests:
            console.print(f"• {result['query']}")
            console.print(f"  Expected: {result['expected_fields']} fields, {result['expected_sources']} sources")
            console.print(f"  Found: {result['found_fields']} fields, {result['found_sources']} sources")
            console.print(f"  Results: {result['results_found']}/{result['min_expected']}")
    
    # Recommendations
    console.print(f"\n[cyan]Recommendations:[/cyan]")
    
    if summary['avg_score'] < 5:
        console.print("• Run topic-seeded crawl to get more relevant content")
        console.print("• Check if opinions index was built successfully")
        console.print("• Verify rules ingestion completed")
    elif summary['pass_rate'] < 0.7:
        console.print("• Consider broader topic queries for crawling")
        console.print("• Review field extraction patterns")
        console.print("• Add more opinion sources")
    else:
        console.print("• Pipeline performing well!")
        console.print("• Consider expanding to full harvest crawl")
        console.print("• Add more evaluation queries for edge cases")

def main():
    """Run smoke tests and generate report."""
    try:
        summary = run_smoke_tests()
        generate_report(summary)
        
        # Save results
        results_path = Path("data/opinions/eval/smoke_test_results.json")
        results_path.parent.mkdir(parents=True, exist_ok=True)
        results_path.write_text(json.dumps(summary, indent=2))
        
        console.print(f"\n[green]Results saved to {results_path}[/green]")
        
        # Return appropriate exit code
        if 'error' in summary:
            return 1
        elif summary['pass_rate'] < 0.5:
            console.print(f"[red]Pipeline needs improvement (pass rate: {summary['pass_rate']:.1%})[/red]")
            return 1
        else:
            console.print(f"[green]Pipeline ready (pass rate: {summary['pass_rate']:.1%})[/green]")
            return 0
            
    except Exception as e:
        console.print(f"[red]Smoke test failed: {e}[/red]")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    import sys
    sys.exit(main())