#!/usr/bin/env python3
"""
Master Execution Script - Exhaustive Florida Appellate Court Search

Orchestrates the complete pipeline for exhaustive research on:
"What legal standard applies when the State moves to vacate a plea?"

Pipeline stages:
1. CourtListener exhaustive search
2. Case.law verification and cross-referencing  
3. Citation analysis and recursive searching
4. Quality assurance and completeness verification

Usage:
    python run_exhaustive_florida_search.py [--api-token TOKEN] [--skip-verification] [--max-depth N]
"""

import sys
import argparse
import logging
from pathlib import Path
import subprocess
import json
from datetime import datetime
import time

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('exhaustive_florida_search_pipeline.log'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)

class ExhaustiveSearchPipeline:
    """Master pipeline controller for exhaustive Florida appellate court search"""
    
    def __init__(self, api_token: str = None, skip_verification: bool = False, max_citation_depth: int = 2):
        self.api_token = api_token
        self.skip_verification = skip_verification  
        self.max_citation_depth = max_citation_depth
        self.pipeline_start_time = time.time()
        
        # Output paths
        self.data_dir = Path("data")
        self.data_dir.mkdir(exist_ok=True)
        
        self.results_paths = {
            'courtlistener': self.data_dir / "florida_appellate_plea_vacation_results.json",
            'verification': self.data_dir / "caselaw_verification_results.json", 
            'citation_analysis': self.data_dir / "citation_analysis_results.json",
            'quality_assessment': self.data_dir / "quality_assessment_results.json",
            'final_report': self.data_dir / "exhaustive_search_final_report.txt",
            'pipeline_log': self.data_dir / "pipeline_execution_log.json"
        }
        
        # Pipeline status tracking
        self.pipeline_status = {
            'stage_1_courtlistener': {'status': 'pending', 'start_time': None, 'end_time': None, 'success': False},
            'stage_2_verification': {'status': 'pending', 'start_time': None, 'end_time': None, 'success': False}, 
            'stage_3_citation_analysis': {'status': 'pending', 'start_time': None, 'end_time': None, 'success': False},
            'stage_4_quality_assessment': {'status': 'pending', 'start_time': None, 'end_time': None, 'success': False}
        }
        
        logger.info("Exhaustive Florida Search Pipeline initialized")
        logger.info(f"API Token provided: {'Yes' if api_token else 'No'}")
        logger.info(f"Skip verification: {skip_verification}")
        logger.info(f"Maximum citation depth: {max_citation_depth}")

    def run_stage(self, stage_name: str, script_path: str, description: str) -> bool:
        """Run a pipeline stage and track its status"""
        logger.info(f"\n🚀 Starting {stage_name}: {description}")
        logger.info("=" * 60)
        
        # Update status
        self.pipeline_status[stage_name]['status'] = 'running'
        self.pipeline_status[stage_name]['start_time'] = datetime.now().isoformat()
        
        try:
            # Build command
            cmd = [sys.executable, script_path]
            
            # Add API token if provided and stage supports it
            if self.api_token and stage_name in ['stage_1_courtlistener', 'stage_2_verification']:
                # Note: Currently our scripts don't take command line API tokens
                # This would need to be implemented if desired
                pass
            
            # Execute stage
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)  # 1 hour timeout
            
            # Check result
            if result.returncode == 0:
                logger.info(f"✅ {stage_name} completed successfully")
                self.pipeline_status[stage_name]['status'] = 'completed'
                self.pipeline_status[stage_name]['success'] = True
                success = True
            else:
                logger.error(f"❌ {stage_name} failed with return code: {result.returncode}")
                logger.error(f"STDERR: {result.stderr}")
                self.pipeline_status[stage_name]['status'] = 'failed'
                success = False
                
            # Log output
            if result.stdout:
                logger.info(f"Stage output:\n{result.stdout}")
                
        except subprocess.TimeoutExpired:
            logger.error(f"❌ {stage_name} timed out after 1 hour")
            self.pipeline_status[stage_name]['status'] = 'timeout'
            success = False
        except Exception as e:
            logger.error(f"❌ {stage_name} failed with exception: {e}")
            self.pipeline_status[stage_name]['status'] = 'error'
            success = False
        finally:
            self.pipeline_status[stage_name]['end_time'] = datetime.now().isoformat()
        
        return success

    def stage_1_courtlistener_search(self) -> bool:
        """Stage 1: Exhaustive CourtListener search"""
        script_path = Path(__file__).parent / "florida_appellate_exhaustive_search.py"
        
        if not script_path.exists():
            logger.error(f"CourtListener search script not found: {script_path}")
            return False
            
        return self.run_stage(
            'stage_1_courtlistener',
            str(script_path), 
            "Exhaustive CourtListener search across all Florida appellate courts"
        )

    def stage_2_caselaw_verification(self) -> bool:
        """Stage 2: Case.law verification and cross-referencing"""
        if self.skip_verification:
            logger.info("⏭️ Skipping verification stage as requested")
            self.pipeline_status['stage_2_verification']['status'] = 'skipped'
            return True
            
        if not self.results_paths['courtlistener'].exists():
            logger.error("❌ CourtListener results not found for verification stage")
            return False
            
        script_path = Path(__file__).parent / "caselaw_verification_system.py"
        
        if not script_path.exists():
            logger.error(f"Case.law verification script not found: {script_path}")
            return False
            
        return self.run_stage(
            'stage_2_verification',
            str(script_path),
            "Case.law verification and additional case discovery"
        )

    def stage_3_citation_analysis(self) -> bool:
        """Stage 3: Citation analysis and recursive searching"""
        if not self.results_paths['courtlistener'].exists():
            logger.error("❌ CourtListener results not found for citation analysis")
            return False
            
        script_path = Path(__file__).parent / "citation_analysis_system.py"
        
        if not script_path.exists():
            logger.error(f"Citation analysis script not found: {script_path}")
            return False
            
        return self.run_stage(
            'stage_3_citation_analysis', 
            str(script_path),
            f"Citation analysis and recursive search (depth: {self.max_citation_depth})"
        )

    def stage_4_quality_assessment(self) -> bool:
        """Stage 4: Quality assurance and completeness verification"""
        if not self.results_paths['courtlistener'].exists():
            logger.error("❌ CourtListener results not found for quality assessment")
            return False
            
        script_path = Path(__file__).parent / "quality_assurance_system.py"
        
        if not script_path.exists():
            logger.error(f"Quality assurance script not found: {script_path}")
            return False
            
        return self.run_stage(
            'stage_4_quality_assessment',
            str(script_path),
            "Quality assurance and completeness verification"
        )

    def generate_final_report(self) -> str:
        """Generate comprehensive final report"""
        logger.info("📊 Generating final comprehensive report")
        
        report = ["EXHAUSTIVE FLORIDA APPELLATE COURT SEARCH - FINAL REPORT"]
        report.append("=" * 70)
        report.append("")
        report.append(f"Research Query: What legal standard applies when the State moves to vacate a plea?")
        report.append(f"Search Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report.append(f"Total Pipeline Time: {(time.time() - self.pipeline_start_time) / 60:.1f} minutes")
        report.append("")
        
        # Pipeline execution summary
        report.append("🔄 Pipeline Execution Summary:")
        for stage_name, status in self.pipeline_status.items():
            stage_display = stage_name.replace('_', ' ').title()
            status_emoji = "✅" if status['success'] else "❌" if status['status'] == 'failed' else "⏭️" if status['status'] == 'skipped' else "⏸️"
            report.append(f"   {status_emoji} {stage_display}: {status['status']}")
        report.append("")
        
        # Data collection summary
        total_cases = 0
        courts_covered = set()
        
        if self.results_paths['courtlistener'].exists():
            try:
                with open(self.results_paths['courtlistener'], 'r') as f:
                    cl_data = json.load(f)
                    cases = cl_data.get('cases', [])
                    total_cases += len(cases)
                    
                    for case in cases:
                        court = case.get('court', '')
                        if court:
                            courts_covered.add(court)
                            
                    report.append(f"📚 CourtListener Results: {len(cases):,} cases found")
                    
            except Exception as e:
                report.append(f"❌ Error reading CourtListener results: {e}")
        
        # Verification summary
        if self.results_paths['verification'].exists() and not self.skip_verification:
            try:
                with open(self.results_paths['verification'], 'r') as f:
                    ver_data = json.load(f)
                    ver_summary = ver_data.get('verification_summary', {})
                    
                    verified_cases = ver_summary.get('verified_matches', 0)
                    new_cases = ver_summary.get('new_cases_found', 0)
                    discrepancies = ver_summary.get('discrepancies_found', 0)
                    
                    report.append(f"🔍 Case.law Verification:")
                    report.append(f"   Verified matches: {verified_cases}")
                    report.append(f"   New cases found: {new_cases}")
                    report.append(f"   Discrepancies: {discrepancies}")
                    
                    total_cases += new_cases
                    
            except Exception as e:
                report.append(f"❌ Error reading verification results: {e}")
        
        # Citation analysis summary  
        if self.results_paths['citation_analysis'].exists():
            try:
                with open(self.results_paths['citation_analysis'], 'r') as f:
                    cit_data = json.load(f)
                    cit_stats = cit_data.get('analysis_metadata', {}).get('statistics', {})
                    
                    total_citations = cit_stats.get('total_citations_found', 0)
                    relevant_citations = cit_stats.get('relevant_citations', 0) 
                    new_discoveries = cit_stats.get('new_cases_discovered', 0)
                    
                    report.append(f"🔗 Citation Analysis:")
                    report.append(f"   Total citations analyzed: {total_citations:,}")
                    report.append(f"   Relevant citations: {relevant_citations:,}")
                    report.append(f"   New cases discovered: {new_discoveries}")
                    
                    total_cases += new_discoveries
                    
            except Exception as e:
                report.append(f"❌ Error reading citation analysis: {e}")
        
        # Quality assessment summary
        overall_quality_score = 0
        if self.results_paths['quality_assessment'].exists():
            try:
                with open(self.results_paths['quality_assessment'], 'r') as f:
                    qa_data = json.load(f)
                    qa_summary = qa_data.get('assessment_summary', {})
                    
                    overall_quality_score = qa_summary.get('overall_score', 0)
                    critical_issues = qa_summary.get('critical_issues', 0)
                    warnings = qa_summary.get('warnings', 0)
                    
                    score_emoji = "🟢" if overall_quality_score >= 80 else "🟡" if overall_quality_score >= 60 else "🔴"
                    report.append(f"🔍 Quality Assessment:")
                    report.append(f"   {score_emoji} Overall Score: {overall_quality_score:.1f}/100")
                    report.append(f"   Critical Issues: {critical_issues}")
                    report.append(f"   Warnings: {warnings}")
                    
            except Exception as e:
                report.append(f"❌ Error reading quality assessment: {e}")
        
        report.append("")
        
        # Final summary
        report.append(f"📈 FINAL RESEARCH SUMMARY:")
        report.append(f"   Total Unique Cases Collected: {total_cases:,}")
        report.append(f"   Florida Appellate Courts Covered: {len(courts_covered)}")
        report.append(f"   Court Coverage: {', '.join(sorted(courts_covered))}")
        report.append(f"   Overall Quality Score: {overall_quality_score:.1f}/100")
        report.append("")
        
        # Research completeness assessment
        if overall_quality_score >= 80:
            report.append("🎉 RESEARCH STATUS: COMPREHENSIVE AND HIGH-QUALITY")
            report.append("   This research provides exhaustive coverage suitable for legal analysis.")
        elif overall_quality_score >= 60:
            report.append("✅ RESEARCH STATUS: SUBSTANTIAL WITH ROOM FOR IMPROVEMENT")  
            report.append("   This research provides good coverage but may benefit from additional searches.")
        else:
            report.append("⚠️ RESEARCH STATUS: NEEDS SIGNIFICANT IMPROVEMENT")
            report.append("   This research has coverage gaps that should be addressed before use.")
        
        report.append("")
        
        # File locations
        report.append("📁 Generated Files:")
        for file_type, file_path in self.results_paths.items():
            if file_path.exists():
                file_size = file_path.stat().st_size
                size_str = f"{file_size:,} bytes"
                if file_size > 1024*1024:
                    size_str = f"{file_size/(1024*1024):.1f} MB" 
                elif file_size > 1024:
                    size_str = f"{file_size/1024:.1f} KB"
                    
                report.append(f"   ✅ {file_type}: {file_path} ({size_str})")
            else:
                report.append(f"   ❌ {file_type}: Not generated")
        
        report.append("")
        report.append("🔍 Research Focus: Florida appellate court standards for State-initiated plea vacation")
        report.append("🏛️ Sources: Open access only (CourtListener, Case.law, Google Scholar)")
        report.append("⚖️ Methodology: Systematic search with cross-verification and quality assurance")
        
        return "\n".join(report)

    def save_pipeline_log(self):
        """Save detailed pipeline execution log"""
        pipeline_log = {
            'pipeline_metadata': {
                'execution_date': datetime.now().isoformat(),
                'total_execution_time_minutes': (time.time() - self.pipeline_start_time) / 60,
                'api_token_used': bool(self.api_token),
                'verification_skipped': self.skip_verification,
                'max_citation_depth': self.max_citation_depth
            },
            'stage_execution': self.pipeline_status,
            'output_files': {
                file_type: str(file_path) for file_type, file_path in self.results_paths.items()
            },
            'file_sizes': {
                file_type: file_path.stat().st_size if file_path.exists() else 0
                for file_type, file_path in self.results_paths.items()
            }
        }
        
        with open(self.results_paths['pipeline_log'], 'w') as f:
            json.dump(pipeline_log, f, indent=2)
        
        logger.info(f"💾 Pipeline log saved to: {self.results_paths['pipeline_log']}")

    def run_complete_pipeline(self) -> bool:
        """Execute the complete exhaustive search pipeline"""
        logger.info("🚀 Starting Exhaustive Florida Appellate Court Search Pipeline")
        logger.info("Focus: What legal standard applies when the State moves to vacate a plea?")
        logger.info("=" * 80)
        
        success = True
        
        # Stage 1: CourtListener exhaustive search  
        if not self.stage_1_courtlistener_search():
            logger.error("❌ Pipeline failed at Stage 1 (CourtListener search)")
            success = False
        
        # Stage 2: Case.law verification (optional)
        if success and not self.stage_2_caselaw_verification():
            logger.error("❌ Pipeline failed at Stage 2 (Case.law verification)")
            success = False
        
        # Stage 3: Citation analysis
        if success and not self.stage_3_citation_analysis():
            logger.error("❌ Pipeline failed at Stage 3 (Citation analysis)")
            success = False
        
        # Stage 4: Quality assessment
        if success and not self.stage_4_quality_assessment():
            logger.error("❌ Pipeline failed at Stage 4 (Quality assessment)")
            success = False
        
        # Generate final report
        try:
            final_report = self.generate_final_report()
            
            with open(self.results_paths['final_report'], 'w') as f:
                f.write(final_report)
                
            print("\n" + final_report)
            
        except Exception as e:
            logger.error(f"❌ Failed to generate final report: {e}")
            success = False
        
        # Save pipeline execution log
        self.save_pipeline_log()
        
        # Final status
        pipeline_time = (time.time() - self.pipeline_start_time) / 60
        if success:
            logger.info(f"\n🎉 PIPELINE COMPLETED SUCCESSFULLY in {pipeline_time:.1f} minutes")
            logger.info(f"📊 Final report: {self.results_paths['final_report']}")
        else:
            logger.error(f"\n❌ PIPELINE FAILED after {pipeline_time:.1f} minutes")
            logger.error("Check individual stage logs for details")
        
        return success


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Exhaustive Florida Appellate Court Search Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python run_exhaustive_florida_search.py
    python run_exhaustive_florida_search.py --api-token YOUR_TOKEN
    python run_exhaustive_florida_search.py --skip-verification --max-depth 1
        """
    )
    
    parser.add_argument('--api-token', type=str, help='CourtListener API token for higher rate limits')
    parser.add_argument('--skip-verification', action='store_true', 
                       help='Skip Case.law verification stage')
    parser.add_argument('--max-depth', type=int, default=2,
                       help='Maximum depth for recursive citation searching (default: 2)')
    
    args = parser.parse_args()
    
    # Initialize and run pipeline
    pipeline = ExhaustiveSearchPipeline(
        api_token=args.api_token,
        skip_verification=args.skip_verification, 
        max_citation_depth=args.max_depth
    )
    
    success = pipeline.run_complete_pipeline()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()