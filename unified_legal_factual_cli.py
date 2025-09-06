#!/usr/bin/env python3
"""
Unified Legal-Factual CLI Tool

Command-line interface for the integrated Legal Authorities + FactualLM system.

This CLI provides access to all integrated capabilities:
- Case creation and management  
- Unified legal and factual search
- Investigation planning and tracking
- Gap analysis and case building
- Cross-system correlation analysis

Usage:
    python unified_legal_factual_cli.py create-case --case-number 24CF001234 --case-name "State v. Doe"
    python unified_legal_factual_cli.py search --query "Fourth Amendment vehicle search"
    python unified_legal_factual_cli.py analyze-case --case-number 24CF001234
"""

import click
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any

# Add src directory to path
sys.path.append(str(Path(__file__).parent / "src"))

from unified_case_manager import UnifiedCaseManager, CaseType
from cross_system_search import CrossSystemSearchEngine
from legal_to_factual_pipeline import LegalToFactualPipeline
from intelligent_case_builder import IntelligentCaseBuilder


@click.group()
def cli():
    """Unified Legal Authorities + FactualLM System CLI."""
    pass


@cli.command()
@click.option("--case-number", required=True, help="Case number")
@click.option("--case-name", required=True, help="Full case name")
@click.option("--client-name", required=True, help="Client name")
@click.option("--charges", required=True, help="Comma-separated list of charges")
@click.option("--facts", required=True, help="Summary of case facts")
@click.option("--case-type", default="criminal", help="Type of case")
@click.option("--jurisdiction", default="Florida", help="Legal jurisdiction")
def create_case(case_number: str, case_name: str, client_name: str, charges: str, 
               facts: str, case_type: str, jurisdiction: str):
    """Create a new unified case."""
    
    click.echo(f"Creating unified case: {case_number}")
    
    try:
        # Initialize case manager
        manager = UnifiedCaseManager()
        
        # Prepare case data
        case_data = {
            "case_number": case_number,
            "case_name": case_name,
            "client_name": client_name,
            "case_type": case_type,
            "charges": [charge.strip() for charge in charges.split(",")],
            "facts_summary": facts,
            "jurisdiction": jurisdiction,
            "evidence_items": [],
            "witness_list": [],
            "timeline": []
        }
        
        # Create case
        unified_case = manager.create_unified_case(case_data)
        
        click.echo("✓ Case created successfully!")
        click.echo(f"Case Number: {unified_case.case_number}")
        click.echo(f"Case Strength: {unified_case.case_strength:.2f}")
        click.echo(f"Legal Theories: {len(unified_case.legal_theories)}")
        click.echo(f"Investigation Priorities: {len(unified_case.investigation_priorities)}")
        
        # Show immediate next steps
        click.echo("\nImmediate Next Steps:")
        for i, priority in enumerate(unified_case.investigation_priorities[:5], 1):
            click.echo(f"  {i}. {priority}")
        
    except Exception as e:
        click.echo(f"Error creating case: {e}", err=True)
        sys.exit(1)


@cli.command()
@click.option("--case-number", required=True, help="Case number to display")
def show_case(case_number: str):
    """Display case information."""
    
    try:
        manager = UnifiedCaseManager()
        case = manager.load_case(case_number)
        
        if not case:
            click.echo(f"Case {case_number} not found", err=True)
            sys.exit(1)
        
        click.echo(f"Case Information: {case_number}")
        click.echo("=" * 50)
        click.echo(f"Case Name: {case.case_name}")
        click.echo(f"Client: {case.client_name}")
        click.echo(f"Type: {case.case_type.value}")
        click.echo(f"Charges: {', '.join(case.charges)}")
        click.echo(f"Case Strength: {case.case_strength:.2f}")
        click.echo(f"Created: {case.created_date.strftime('%Y-%m-%d')}")
        click.echo(f"Last Updated: {case.last_updated.strftime('%Y-%m-%d')}")
        
        click.echo(f"\nLegal Theories ({len(case.legal_theories)}):")
        for theory in case.legal_theories:
            click.echo(f"  • {theory.name} (strength: {theory.strength_score:.2f})")
        
        click.echo(f"\nConstitutional Issues ({len(case.constitutional_issues)}):")
        for issue in case.constitutional_issues:
            click.echo(f"  • {issue}")
        
        click.echo(f"\nInvestigation Priorities:")
        for priority in case.investigation_priorities[:10]:
            click.echo(f"  • {priority}")
        
    except Exception as e:
        click.echo(f"Error displaying case: {e}", err=True)
        sys.exit(1)


@cli.command()
@click.option("--query", required=True, help="Search query")
@click.option("--case-number", help="Specific case to search within")
@click.option("--search-type", default="unified", 
              type=click.Choice(["unified", "legal", "factual"]),
              help="Type of search to perform")
@click.option("--max-results", default=10, help="Maximum results to return")
def search(query: str, case_number: str, search_type: str, max_results: int):
    """Perform unified search across legal authorities and case facts."""
    
    click.echo(f"Searching for: '{query}'")
    click.echo(f"Search type: {search_type}")
    
    try:
        search_engine = CrossSystemSearchEngine()
        
        if search_type == "legal":
            results = search_engine._search_legal_authorities(query, max_results)
            
            click.echo(f"\nLegal Authorities Found ({len(results)}):")
            for i, result in enumerate(results, 1):
                click.echo(f"{i}. {result.title}")
                click.echo(f"   Type: {result.doc_type}")
                click.echo(f"   Score: {result.score:.3f}")
                click.echo(f"   Snippet: {result.snippet[:100]}...")
                click.echo()
        
        elif search_type == "factual":
            results = search_engine._search_case_facts(query, case_number, max_results)
            
            click.echo(f"\nCase Facts Found ({len(results)}):")
            for i, result in enumerate(results, 1):
                click.echo(f"{i}. Case: {result['case_number']}")
                click.echo(f"   Type: {result['fact_type']}")
                click.echo(f"   Content: {result['content'][:100]}...")
                click.echo(f"   Relevance: {result['relevance_score']:.3f}")
                click.echo()
        
        else:  # unified search
            results = search_engine.unified_search(
                query, case_number, True, max_results
            )
            
            click.echo(f"\nUnified Search Results:")
            click.echo(f"Confidence Score: {results.confidence_score:.3f}")
            
            click.echo(f"\nLegal Authorities ({len(results.legal_results)}):")
            for i, result in enumerate(results.legal_results[:5], 1):
                click.echo(f"  {i}. {result.title} (score: {result.score:.3f})")
            
            click.echo(f"\nFactual Results ({len(results.factual_results)}):")
            for i, result in enumerate(results.factual_results[:5], 1):
                content = result.get('content', '')[:80] + "..." if len(result.get('content', '')) > 80 else result.get('content', '')
                click.echo(f"  {i}. {content}")
            
            click.echo(f"\nCorrelations ({len(results.correlations)}):")
            for corr in results.correlations:
                click.echo(f"  • {corr['legal_element']}: {corr['strength_score']:.2f}")
            
            click.echo(f"\nRecommendations:")
            for rec in results.recommendations:
                click.echo(f"  • {rec}")
        
    except Exception as e:
        click.echo(f"Error performing search: {e}", err=True)
        sys.exit(1)


@cli.command()
@click.option("--legal-issue", required=True, help="Legal issue or question")
@click.option("--fact-pattern", required=True, help="Factual pattern or circumstances")
@click.option("--jurisdiction", default="Florida", help="Legal jurisdiction")
def complex_query(legal_issue: str, fact_pattern: str, jurisdiction: str):
    """Perform complex legal-factual analysis query."""
    
    click.echo(f"Complex Analysis Query:")
    click.echo(f"Legal Issue: {legal_issue}")
    click.echo(f"Fact Pattern: {fact_pattern}")
    click.echo(f"Jurisdiction: {jurisdiction}")
    
    try:
        search_engine = CrossSystemSearchEngine()
        results = search_engine.complex_legal_factual_query(
            legal_issue, fact_pattern, jurisdiction
        )
        
        click.echo(f"\nAnalysis Results:")
        click.echo(f"Confidence: {results['confidence']:.3f}")
        click.echo(f"Legal Authorities: {len(results['legal_authorities'])}")
        click.echo(f"Matching Cases: {len(results['matching_cases'])}")
        
        click.echo(f"\nElement Analysis:")
        for element, analysis in results['element_analysis'].items():
            click.echo(f"  {element}:")
            click.echo(f"    Supporting Facts: {analysis['supporting_facts']}")
            click.echo(f"    Strength: {analysis['strength']:.2f}")
            if analysis['gaps']:
                click.echo(f"    Gaps: {', '.join(analysis['gaps'])}")
        
        click.echo(f"\nStrategic Recommendations:")
        for rec in results['strategic_recommendations']:
            click.echo(f"  • {rec}")
        
    except Exception as e:
        click.echo(f"Error in complex query: {e}", err=True)
        sys.exit(1)


@cli.command()
@click.option("--case-number", required=True, help="Case number to analyze")
def analyze_case(case_number: str):
    """Perform comprehensive case strength analysis."""
    
    click.echo(f"Analyzing case strength: {case_number}")
    
    try:
        builder = IntelligentCaseBuilder()
        analysis = builder.perform_comprehensive_analysis(case_number)
        
        click.echo(f"\nCase Strength Analysis:")
        click.echo("=" * 50)
        click.echo(f"Overall Strength: {analysis.overall_strength.value}")
        click.echo(f"Strength Score: {analysis.strength_score:.3f}")
        click.echo(f"Success Probability: {analysis.success_probability:.3f}")
        
        click.echo(f"\nStrength Breakdown:")
        click.echo(f"  Legal Strength: {analysis.legal_strength:.3f}")
        click.echo(f"  Factual Strength: {analysis.factual_strength:.3f}")
        click.echo(f"  Procedural Strength: {analysis.procedural_strength:.3f}")
        
        click.echo(f"\nGap Analysis:")
        click.echo(f"  Legal Gaps: {len(analysis.legal_gaps)}")
        click.echo(f"  Factual Gaps: {len(analysis.factual_gaps)}")
        
        # Show critical gaps
        critical_legal = [g for g in analysis.legal_gaps if g.severity.value == "critical"]
        critical_factual = [g for g in analysis.factual_gaps if g.severity.value == "critical"]
        
        if critical_legal:
            click.echo(f"\nCritical Legal Gaps:")
            for gap in critical_legal:
                click.echo(f"  • {gap.element}: {gap.description}")
        
        if critical_factual:
            click.echo(f"\nCritical Factual Gaps:")
            for gap in critical_factual:
                click.echo(f"  • {gap.element}: {gap.description}")
        
        click.echo(f"\nPriority Actions:")
        for i, action in enumerate(analysis.priority_actions[:10], 1):
            click.echo(f"  {i}. {action}")
        
        click.echo(f"\nRisk Factors:")
        for risk in analysis.risk_factors:
            click.echo(f"  • {risk}")
        
        click.echo(f"\nOpportunities:")
        for opp in analysis.opportunities:
            click.echo(f"  • {opp}")
        
        click.echo(f"\nLikely Outcomes:")
        for outcome, probability in analysis.likely_outcomes.items():
            click.echo(f"  {outcome.replace('_', ' ').title()}: {probability:.1%}")
        
    except Exception as e:
        click.echo(f"Error analyzing case: {e}", err=True)
        sys.exit(1)


@cli.command()
@click.option("--case-number", required=True, help="Case number")
def create_investigation_plan(case_number: str):
    """Create investigation plan for a case."""
    
    click.echo(f"Creating investigation plan for: {case_number}")
    
    try:
        pipeline = LegalToFactualPipeline()
        manager = UnifiedCaseManager()
        
        # Get case data
        case = manager.load_case(case_number)
        if not case:
            click.echo(f"Case {case_number} not found", err=True)
            sys.exit(1)
        
        # Create legal analysis
        legal_analysis = {
            "charges": case.charges,
            "constitutional_issues": case.constitutional_issues,
            "elements": {}
        }
        
        case_data = {
            "case_number": case.case_number,
            "charges": case.charges,
            "facts_summary": case.facts_summary,
            "witness_list": [{"name": "Sample Witness"}]  # Simplified
        }
        
        # Create investigation plan
        plan = pipeline.create_investigation_plan(legal_analysis, case_data)
        
        click.echo(f"\nInvestigation Plan Created:")
        click.echo("=" * 50)
        click.echo(f"Case: {plan.case_number}")
        click.echo(f"Legal Theory: {plan.legal_theory}")
        click.echo(f"Deadline: {plan.investigation_deadline.strftime('%Y-%m-%d')}")
        click.echo(f"Estimated Hours: {plan.estimated_hours}")
        click.echo(f"Budget Estimate: ${plan.budget_estimate:,.2f}")
        
        click.echo(f"\nTask Summary:")
        click.echo(f"  Critical: {len(plan.critical_tasks)}")
        click.echo(f"  High Priority: {len(plan.high_priority_tasks)}")
        click.echo(f"  Medium Priority: {len(plan.medium_priority_tasks)}")
        click.echo(f"  Low Priority: {len(plan.low_priority_tasks)}")
        
        click.echo(f"\nCritical Tasks:")
        for task in plan.critical_tasks[:5]:
            click.echo(f"  • {task.description}")
            click.echo(f"    Priority: {task.priority}")
            click.echo(f"    Deadline: {task.deadline.strftime('%Y-%m-%d') if task.deadline else 'TBD'}")
        
        # Export checklist
        checklist_path = Path(f"investigation_plan_{case_number}.json")
        pipeline.export_investigation_checklist(plan, checklist_path)
        click.echo(f"\nDetailed checklist saved to: {checklist_path}")
        
    except Exception as e:
        click.echo(f"Error creating investigation plan: {e}", err=True)
        sys.exit(1)


@cli.command()
@click.option("--case-number", required=True, help="Case number")
def generate_report(case_number: str):
    """Generate comprehensive case report."""
    
    click.echo(f"Generating comprehensive report for: {case_number}")
    
    try:
        builder = IntelligentCaseBuilder()
        report = builder.generate_case_report(case_number)
        
        # Save report
        report_path = Path(f"case_report_{case_number}_{datetime.now().strftime('%Y%m%d')}.json")
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        
        click.echo(f"\nReport Generated Successfully!")
        click.echo(f"Saved to: {report_path}")
        
        # Show summary
        summary = report['case_summary']
        strength = report['strength_assessment']
        
        click.echo(f"\nCase Summary:")
        click.echo(f"  Case: {summary['case_name']}")
        click.echo(f"  Client: {summary['client']}")
        click.echo(f"  Charges: {', '.join(summary['charges'])}")
        
        click.echo(f"\nStrength Assessment:")
        click.echo(f"  Overall: {strength['overall_strength']}")
        click.echo(f"  Score: {strength['strength_score']:.3f}")
        click.echo(f"  Success Probability: {strength['success_probability']:.1%}")
        
        click.echo(f"\nGap Analysis:")
        gaps = report['gap_analysis']
        click.echo(f"  Legal Gaps: {gaps['legal_gaps']}")
        click.echo(f"  Factual Gaps: {gaps['factual_gaps']}")
        click.echo(f"  Critical Gaps: {gaps['critical_gaps']}")
        
        click.echo(f"\nEvidence Analysis:")
        evidence = report['evidence_analysis']
        click.echo(f"  Total Evidence: {evidence['total_evidence']}")
        click.echo(f"  Strong Evidence: {evidence['strong_evidence']}")
        click.echo(f"  Admissibility Concerns: {evidence['admissibility_concerns']}")
        
    except Exception as e:
        click.echo(f"Error generating report: {e}", err=True)
        sys.exit(1)


@cli.command()
def demo():
    """Run a comprehensive demo of the integrated system."""
    
    click.echo("Unified Legal-Factual System Demo")
    click.echo("=" * 50)
    
    # Sample case data
    case_data = {
        "case_number": "DEMO-2024-001",
        "case_name": "State of Florida v. Demo Client",
        "client_name": "Demo Client",
        "charges": "Possession of Controlled Substance,Resisting Arrest",
        "facts": "Defendant stopped for traffic violation. Officer claimed to smell marijuana and searched vehicle. Found small baggie with white substance. Defendant became agitated during arrest.",
        "case_type": "criminal",
        "jurisdiction": "Florida"
    }
    
    try:
        click.echo("1. Creating demo case...")
        ctx = click.Context(create_case)
        ctx.invoke(create_case, **case_data)
        
        click.echo("\n2. Performing unified search...")
        ctx = click.Context(search)
        ctx.invoke(search, query="marijuana possession traffic stop", search_type="unified", max_results=5)
        
        click.echo("\n3. Complex legal-factual analysis...")
        ctx = click.Context(complex_query)
        ctx.invoke(complex_query, 
                  legal_issue="Fourth Amendment violation", 
                  fact_pattern="warrantless vehicle search")
        
        click.echo("\n4. Case strength analysis...")
        ctx = click.Context(analyze_case)
        ctx.invoke(analyze_case, case_number="DEMO-2024-001")
        
        click.echo("\n5. Investigation planning...")
        ctx = click.Context(create_investigation_plan)
        ctx.invoke(create_investigation_plan, case_number="DEMO-2024-001")
        
        click.echo("\n6. Generating comprehensive report...")
        ctx = click.Context(generate_report)
        ctx.invoke(generate_report, case_number="DEMO-2024-001")
        
        click.echo("\n✓ Demo completed successfully!")
        click.echo("Check generated files for detailed outputs.")
        
    except Exception as e:
        click.echo(f"Demo failed: {e}", err=True)
        sys.exit(1)


if __name__ == "__main__":
    cli()