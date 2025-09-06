#!/usr/bin/env python3
"""
Quality Assurance and Completeness Verification System

Comprehensive QA system to verify the completeness and quality of
Florida appellate court plea vacation standard research.

Ensures:
- Timeline coverage (1950-2024)
- Court parity across all 7 appellate courts
- Citation integrity and cross-references
- Coverage of all relevant Florida Rules
- Detection of potential gaps or systematic errors
"""

import json
import logging
import re
from pathlib import Path
from typing import Dict, List, Set, Optional, Tuple
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from collections import defaultdict, Counter
import statistics

logger = logging.getLogger(__name__)

@dataclass
class QualityMetric:
    """Individual quality assurance metric"""
    metric_name: str
    expected_value: float
    actual_value: float
    passed: bool
    severity: str  # 'critical', 'warning', 'info'
    details: str

@dataclass  
class CompletenessGap:
    """Identified gap in research completeness"""
    gap_type: str
    description: str
    affected_courts: List[str]
    affected_years: List[str]
    severity: str
    recommended_action: str

@dataclass
class QualityAssessment:
    """Complete quality assessment result"""
    overall_score: float  # 0-100
    total_metrics_checked: int
    metrics_passed: int
    critical_issues: int
    warnings: int
    completeness_gaps: List[CompletenessGap]
    quality_metrics: List[QualityMetric]
    recommendations: List[str]

class QualityAssuranceEngine:
    """Engine for comprehensive quality assurance and completeness verification"""
    
    # Quality thresholds and expectations
    QUALITY_THRESHOLDS = {
        'min_cases_per_court': 20,  # Minimum cases per appellate court
        'min_years_coverage': 30,   # Minimum years of coverage
        'min_recent_coverage': 5,   # Must have cases from last 5 years
        'min_citation_accuracy': 0.85,  # 85% citation accuracy
        'max_duplicate_rate': 0.05,     # Max 5% duplicates
        'min_relevance_score': 0.3,     # Minimum average relevance
        'min_cross_verification': 0.7   # 70% cross-verification rate
    }
    
    # Expected key cases and statutes that should be found
    EXPECTED_AUTHORITIES = {
        'key_rules': [
            'Rule 3.170', 'Rule 3.850', 'Rule 9.140',
            'Florida Rule of Criminal Procedure 3.170',
            'Florida Rule of Criminal Procedure 3.850'
        ],
        'key_statutes': [
            '812.014', '775.15', '812.035',  # From our original statute analysis
        ],
        'key_terms': [
            'manifest injustice', 'good cause', 'involuntary plea',
            'ineffective assistance of counsel', 'plea withdrawal',
            'vacate plea', 'withdraw plea'
        ],
        'landmark_cases': [
            # These would be identified through legal research
            'Campbell v. State',  # Known FL case on manifest injustice
            'Hill v. Lockhart',   # Federal ineffective assistance standard
        ]
    }
    
    def __init__(self):
        """Initialize quality assurance system"""
        self.assessment_results: List[QualityMetric] = []
        self.completeness_gaps: List[CompletenessGap] = []
        self.recommendations: List[str] = []
        
        # Data containers for analysis
        self.cases_data: List[Dict] = []
        self.verification_data: Dict = {}
        self.citation_data: Dict = {}
        
        logger.info("Quality Assurance Engine initialized")

    def load_research_data(self, cases_path: str, verification_path: str = None, 
                          citation_path: str = None):
        """Load all research data for quality assessment"""
        
        # Load main case results
        if Path(cases_path).exists():
            with open(cases_path, 'r') as f:
                case_data = json.load(f)
                self.cases_data = case_data.get('cases', [])
        else:
            logger.error(f"Cases data not found: {cases_path}")
            raise FileNotFoundError(f"Required data file not found: {cases_path}")
        
        # Load verification data (optional)
        if verification_path and Path(verification_path).exists():
            with open(verification_path, 'r') as f:
                self.verification_data = json.load(f)
        
        # Load citation analysis (optional)
        if citation_path and Path(citation_path).exists():
            with open(citation_path, 'r') as f:
                self.citation_data = json.load(f)
        
        logger.info(f"Loaded {len(self.cases_data)} cases for quality assessment")

    def assess_temporal_coverage(self) -> List[QualityMetric]:
        """Assess timeline coverage and temporal distribution"""
        metrics = []
        
        # Extract years from cases
        case_years = []
        invalid_dates = 0
        
        for case in self.cases_data:
            date_filed = case.get('date_filed', '')
            if date_filed:
                # Extract year from various date formats
                year_match = re.search(r'(\d{4})', date_filed)
                if year_match:
                    year = int(year_match.group(1))
                    if 1950 <= year <= 2024:  # Reasonable bounds
                        case_years.append(year)
                    else:
                        invalid_dates += 1
                else:
                    invalid_dates += 1
        
        if not case_years:
            metrics.append(QualityMetric(
                metric_name="temporal_coverage",
                expected_value=30,
                actual_value=0,
                passed=False,
                severity="critical",
                details="No valid case dates found"
            ))
            return metrics
        
        # Calculate coverage metrics
        earliest_year = min(case_years)
        latest_year = max(case_years)
        years_covered = latest_year - earliest_year + 1
        unique_years = len(set(case_years))
        
        # Check minimum coverage requirement
        min_coverage_met = years_covered >= self.QUALITY_THRESHOLDS['min_years_coverage']
        metrics.append(QualityMetric(
            metric_name="years_coverage",
            expected_value=self.QUALITY_THRESHOLDS['min_years_coverage'],
            actual_value=years_covered,
            passed=min_coverage_met,
            severity="critical" if not min_coverage_met else "info",
            details=f"Coverage from {earliest_year} to {latest_year} ({years_covered} years)"
        ))
        
        # Check recent coverage (last 5 years)
        current_year = datetime.now().year
        recent_years = [y for y in case_years if y >= current_year - 5]
        recent_coverage_met = len(recent_years) >= self.QUALITY_THRESHOLDS['min_recent_coverage']
        
        metrics.append(QualityMetric(
            metric_name="recent_coverage",
            expected_value=self.QUALITY_THRESHOLDS['min_recent_coverage'],
            actual_value=len(recent_years),
            passed=recent_coverage_met,
            severity="warning" if not recent_coverage_met else "info",
            details=f"{len(recent_years)} cases from last 5 years ({current_year-5}-{current_year})"
        ))
        
        # Check for temporal gaps (years with no cases)
        year_range = set(range(earliest_year, latest_year + 1))
        covered_years = set(case_years)
        gap_years = year_range - covered_years
        
        if gap_years:
            gap_severity = "warning" if len(gap_years) < 5 else "critical"
            self.completeness_gaps.append(CompletenessGap(
                gap_type="temporal_gap",
                description=f"No cases found for {len(gap_years)} years",
                affected_courts=["All courts"],
                affected_years=[str(year) for year in sorted(gap_years)],
                severity=gap_severity,
                recommended_action="Investigate whether these gaps represent actual lack of cases or search limitations"
            ))
        
        # Assess temporal distribution evenness
        year_counts = Counter(case_years)
        year_distribution = list(year_counts.values())
        
        if len(year_distribution) > 1:
            cv = statistics.stdev(year_distribution) / statistics.mean(year_distribution)  # Coefficient of variation
            distribution_even = cv < 1.5  # Arbitrary threshold for "evenness"
            
            metrics.append(QualityMetric(
                metric_name="temporal_distribution_evenness",
                expected_value=1.5,
                actual_value=cv,
                passed=distribution_even,
                severity="info",
                details=f"Cases distributed across {unique_years} unique years (CV: {cv:.2f})"
            ))
        
        return metrics

    def assess_court_coverage(self) -> List[QualityMetric]:
        """Assess coverage across all Florida appellate courts"""
        metrics = []
        
        # Expected Florida appellate courts
        expected_courts = {
            'Florida Supreme Court',
            '1st District Court of Appeal',
            '2nd District Court of Appeal', 
            '3rd District Court of Appeal',
            '4th District Court of Appeal',
            '5th District Court of Appeal',
            '6th District Court of Appeal'
        }
        
        # Count cases by court
        court_counts = defaultdict(int)
        for case in self.cases_data:
            court = case.get('court', '').strip()
            if court:
                court_counts[court] += 1
        
        # Check coverage for each expected court
        courts_with_insufficient_coverage = []
        courts_missing = []
        
        for expected_court in expected_courts:
            count = court_counts.get(expected_court, 0)
            min_required = self.QUALITY_THRESHOLDS['min_cases_per_court']
            
            if count == 0:
                courts_missing.append(expected_court)
            elif count < min_required:
                courts_with_insufficient_coverage.append((expected_court, count))
        
        # Missing courts metric
        all_courts_covered = len(courts_missing) == 0
        metrics.append(QualityMetric(
            metric_name="all_courts_covered",
            expected_value=len(expected_courts),
            actual_value=len(expected_courts) - len(courts_missing),
            passed=all_courts_covered,
            severity="critical" if courts_missing else "info",
            details=f"Missing courts: {', '.join(courts_missing)}" if courts_missing else "All expected courts represented"
        ))
        
        # Court coverage sufficiency
        sufficient_coverage_count = sum(1 for court in expected_courts 
                                      if court_counts.get(court, 0) >= min_required)
        coverage_sufficient = sufficient_coverage_count == len(expected_courts)
        
        metrics.append(QualityMetric(
            metric_name="court_coverage_sufficiency", 
            expected_value=len(expected_courts),
            actual_value=sufficient_coverage_count,
            passed=coverage_sufficient,
            severity="warning" if not coverage_sufficient else "info",
            details=f"{sufficient_coverage_count}/{len(expected_courts)} courts meet minimum case threshold"
        ))
        
        # Court parity (evenness of distribution)
        if len(court_counts) > 1:
            counts = [court_counts.get(court, 0) for court in expected_courts]
            non_zero_counts = [c for c in counts if c > 0]
            
            if len(non_zero_counts) > 1:
                cv = statistics.stdev(non_zero_counts) / statistics.mean(non_zero_counts)
                parity_good = cv < 1.0  # Reasonable variation
                
                metrics.append(QualityMetric(
                    metric_name="court_parity",
                    expected_value=1.0,
                    actual_value=cv,
                    passed=parity_good,
                    severity="info",
                    details=f"Court distribution coefficient of variation: {cv:.2f}"
                ))
        
        # Record gaps for insufficient coverage
        for court, count in courts_with_insufficient_coverage:
            self.completeness_gaps.append(CompletenessGap(
                gap_type="court_coverage",
                description=f"Insufficient cases for {court}",
                affected_courts=[court],
                affected_years=["All years"],
                severity="warning",
                recommended_action=f"Search for additional {court} cases (found {count}, need {min_required})"
            ))
        
        return metrics

    def assess_authority_coverage(self) -> List[QualityMetric]:
        """Assess coverage of expected legal authorities and precedents"""
        metrics = []
        
        # Combine all case text for searching
        all_text = ""
        for case in self.cases_data:
            title = case.get('title', '')
            content = case.get('full_text', '')
            all_text += f" {title} {content}".lower()
        
        # Check coverage of expected rules
        rules_found = 0
        missing_rules = []
        
        for rule in self.EXPECTED_AUTHORITIES['key_rules']:
            rule_patterns = [
                rule.lower(),
                rule.lower().replace('rule ', 'fla. r. crim. p. '),
                rule.lower().replace('florida rule of criminal procedure ', 'rule ')
            ]
            
            if any(pattern in all_text for pattern in rule_patterns):
                rules_found += 1
            else:
                missing_rules.append(rule)
        
        rules_coverage_good = rules_found >= len(self.EXPECTED_AUTHORITIES['key_rules']) * 0.8
        metrics.append(QualityMetric(
            metric_name="rules_coverage",
            expected_value=len(self.EXPECTED_AUTHORITIES['key_rules']),
            actual_value=rules_found,
            passed=rules_coverage_good,
            severity="warning" if not rules_coverage_good else "info",
            details=f"Found {rules_found}/{len(self.EXPECTED_AUTHORITIES['key_rules'])} expected rules"
        ))
        
        # Check coverage of key terms
        terms_found = 0
        missing_terms = []
        
        for term in self.EXPECTED_AUTHORITIES['key_terms']:
            if term.lower() in all_text:
                terms_found += 1
            else:
                missing_terms.append(term)
        
        terms_coverage_good = terms_found >= len(self.EXPECTED_AUTHORITIES['key_terms']) * 0.7
        metrics.append(QualityMetric(
            metric_name="key_terms_coverage",
            expected_value=len(self.EXPECTED_AUTHORITIES['key_terms']),
            actual_value=terms_found,
            passed=terms_coverage_good,
            severity="warning" if not terms_coverage_good else "info",
            details=f"Found {terms_found}/{len(self.EXPECTED_AUTHORITIES['key_terms'])} key legal terms"
        ))
        
        # Check for landmark cases
        landmark_cases_found = 0
        for landmark in self.EXPECTED_AUTHORITIES['landmark_cases']:
            landmark_pattern = landmark.lower().replace(' v. ', ' ')
            if landmark_pattern in all_text:
                landmark_cases_found += 1
        
        metrics.append(QualityMetric(
            metric_name="landmark_cases_coverage",
            expected_value=len(self.EXPECTED_AUTHORITIES['landmark_cases']),
            actual_value=landmark_cases_found,
            passed=landmark_cases_found > 0,
            severity="info",
            details=f"Found {landmark_cases_found}/{len(self.EXPECTED_AUTHORITIES['landmark_cases'])} landmark cases"
        ))
        
        # Record gaps
        if missing_rules:
            self.completeness_gaps.append(CompletenessGap(
                gap_type="authority_coverage",
                description=f"Missing expected rules: {', '.join(missing_rules)}",
                affected_courts=["All courts"],
                affected_years=["All years"],
                severity="warning",
                recommended_action="Search specifically for cases mentioning these rules"
            ))
        
        return metrics

    def assess_data_quality(self) -> List[QualityMetric]:
        """Assess overall data quality metrics"""
        metrics = []
        
        # Check for duplicates
        case_titles = [case.get('title', '') for case in self.cases_data]
        case_citations = [case.get('citation', '') for case in self.cases_data]
        
        # Title-based duplicate detection
        title_counts = Counter(case_titles)
        duplicates = sum(1 for count in title_counts.values() if count > 1)
        duplicate_rate = duplicates / len(self.cases_data) if self.cases_data else 0
        
        duplicate_rate_acceptable = duplicate_rate <= self.QUALITY_THRESHOLDS['max_duplicate_rate']
        metrics.append(QualityMetric(
            metric_name="duplicate_rate",
            expected_value=self.QUALITY_THRESHOLDS['max_duplicate_rate'],
            actual_value=duplicate_rate,
            passed=duplicate_rate_acceptable,
            severity="warning" if not duplicate_rate_acceptable else "info",
            details=f"{duplicates} potential duplicates ({duplicate_rate:.2%} rate)"
        ))
        
        # Check completeness of case data
        complete_cases = 0
        required_fields = ['title', 'citation', 'court', 'date_filed', 'full_text']
        
        for case in self.cases_data:
            if all(case.get(field, '').strip() for field in required_fields):
                complete_cases += 1
        
        completeness_rate = complete_cases / len(self.cases_data) if self.cases_data else 0
        completeness_good = completeness_rate >= 0.9  # 90% completeness threshold
        
        metrics.append(QualityMetric(
            metric_name="data_completeness",
            expected_value=0.9,
            actual_value=completeness_rate,
            passed=completeness_good,
            severity="warning" if not completeness_good else "info",
            details=f"{complete_cases}/{len(self.cases_data)} cases have complete data ({completeness_rate:.1%})"
        ))
        
        # Check relevance scores
        relevance_scores = [case.get('relevance_score', 0) for case in self.cases_data]
        avg_relevance = statistics.mean(relevance_scores) if relevance_scores else 0
        
        relevance_good = avg_relevance >= self.QUALITY_THRESHOLDS['min_relevance_score']
        metrics.append(QualityMetric(
            metric_name="average_relevance",
            expected_value=self.QUALITY_THRESHOLDS['min_relevance_score'],
            actual_value=avg_relevance,
            passed=relevance_good,
            severity="warning" if not relevance_good else "info",
            details=f"Average relevance score: {avg_relevance:.3f}"
        ))
        
        return metrics

    def assess_cross_verification(self) -> List[QualityMetric]:
        """Assess cross-verification between different sources"""
        metrics = []
        
        if not self.verification_data:
            metrics.append(QualityMetric(
                metric_name="cross_verification_available",
                expected_value=1,
                actual_value=0,
                passed=False,
                severity="warning",
                details="No verification data available for cross-checking"
            ))
            return metrics
        
        # Check verification statistics if available
        verification_summary = self.verification_data.get('verification_summary', {})
        
        verified_cases = verification_summary.get('verified_matches', 0)
        total_checked = verification_summary.get('courtlistener_cases_checked', 0)
        
        if total_checked > 0:
            verification_rate = verified_cases / total_checked
            verification_good = verification_rate >= self.QUALITY_THRESHOLDS['min_cross_verification']
            
            metrics.append(QualityMetric(
                metric_name="cross_verification_rate",
                expected_value=self.QUALITY_THRESHOLDS['min_cross_verification'],
                actual_value=verification_rate,
                passed=verification_good,
                severity="warning" if not verification_good else "info",
                details=f"{verified_cases}/{total_checked} cases cross-verified ({verification_rate:.1%})"
            ))
            
            # Check for discrepancies
            discrepancies = verification_summary.get('discrepancies_found', 0)
            if discrepancies > 0:
                metrics.append(QualityMetric(
                    metric_name="verification_discrepancies",
                    expected_value=0,
                    actual_value=discrepancies,
                    passed=discrepancies == 0,
                    severity="info",
                    details=f"{discrepancies} discrepancies found between sources"
                ))
        
        return metrics

    def generate_recommendations(self):
        """Generate recommendations based on quality assessment"""
        self.recommendations = []
        
        # Analyze failed metrics to generate targeted recommendations
        critical_failures = [m for m in self.assessment_results if not m.passed and m.severity == 'critical']
        warnings = [m for m in self.assessment_results if not m.passed and m.severity == 'warning']
        
        if critical_failures:
            self.recommendations.append("🚨 CRITICAL ISSUES FOUND - Research may be incomplete:")
            for failure in critical_failures:
                self.recommendations.append(f"   • {failure.metric_name}: {failure.details}")
        
        # Specific recommendations based on gaps
        court_gaps = [g for g in self.completeness_gaps if g.gap_type == 'court_coverage']
        if court_gaps:
            self.recommendations.append("📍 Expand search in under-represented courts:")
            for gap in court_gaps:
                self.recommendations.append(f"   • {gap.description} - {gap.recommended_action}")
        
        temporal_gaps = [g for g in self.completeness_gaps if g.gap_type == 'temporal_gap']
        if temporal_gaps:
            self.recommendations.append("📅 Address temporal coverage gaps:")
            for gap in temporal_gaps:
                years_sample = gap.affected_years[:5]  # Show first 5 years
                more_indicator = f" and {len(gap.affected_years) - 5} more" if len(gap.affected_years) > 5 else ""
                self.recommendations.append(f"   • Missing years: {', '.join(years_sample)}{more_indicator}")
        
        authority_gaps = [g for g in self.completeness_gaps if g.gap_type == 'authority_coverage']
        if authority_gaps:
            self.recommendations.append("⚖️ Search for missing legal authorities:")
            for gap in authority_gaps:
                self.recommendations.append(f"   • {gap.description}")
        
        # General recommendations
        if warnings:
            self.recommendations.append("⚠️ Quality improvements recommended:")
            warning_types = set(w.metric_name for w in warnings)
            for warning_type in warning_types:
                if warning_type == 'duplicate_rate':
                    self.recommendations.append("   • Review and remove duplicate cases")
                elif warning_type == 'data_completeness':
                    self.recommendations.append("   • Fill missing data fields where possible")
                elif warning_type == 'average_relevance':
                    self.recommendations.append("   • Consider refining search terms for higher relevance")

    def calculate_overall_score(self) -> float:
        """Calculate overall quality score (0-100)"""
        if not self.assessment_results:
            return 0.0
        
        # Weight different types of metrics
        weights = {
            'critical': 3.0,
            'warning': 2.0,
            'info': 1.0
        }
        
        total_weight = 0
        weighted_score = 0
        
        for metric in self.assessment_results:
            weight = weights.get(metric.severity, 1.0)
            total_weight += weight
            
            if metric.passed:
                weighted_score += weight
        
        if total_weight == 0:
            return 0.0
        
        return round((weighted_score / total_weight) * 100, 1)

    def run_complete_assessment(self) -> QualityAssessment:
        """Run complete quality assessment"""
        logger.info("🔍 Running comprehensive quality assessment")
        
        self.assessment_results = []
        self.completeness_gaps = []
        
        # Run all assessment modules
        self.assessment_results.extend(self.assess_temporal_coverage())
        self.assessment_results.extend(self.assess_court_coverage())
        self.assessment_results.extend(self.assess_authority_coverage())
        self.assessment_results.extend(self.assess_data_quality())
        self.assessment_results.extend(self.assess_cross_verification())
        
        # Generate recommendations
        self.generate_recommendations()
        
        # Calculate overall score
        overall_score = self.calculate_overall_score()
        
        # Count metrics by result
        total_metrics = len(self.assessment_results)
        passed_metrics = sum(1 for m in self.assessment_results if m.passed)
        critical_issues = sum(1 for m in self.assessment_results if not m.passed and m.severity == 'critical')
        warnings = sum(1 for m in self.assessment_results if not m.passed and m.severity == 'warning')
        
        # Create final assessment
        assessment = QualityAssessment(
            overall_score=overall_score,
            total_metrics_checked=total_metrics,
            metrics_passed=passed_metrics,
            critical_issues=critical_issues,
            warnings=warnings,
            completeness_gaps=self.completeness_gaps,
            quality_metrics=self.assessment_results,
            recommendations=self.recommendations
        )
        
        logger.info(f"✅ Quality assessment complete: {overall_score:.1f}/100")
        return assessment

    def generate_assessment_report(self, assessment: QualityAssessment) -> str:
        """Generate human-readable quality assessment report"""
        report = ["Quality Assurance and Completeness Report"]
        report.append("=" * 50)
        report.append("")
        
        # Overall score and summary
        score_emoji = "🟢" if assessment.overall_score >= 80 else "🟡" if assessment.overall_score >= 60 else "🔴"
        report.append(f"{score_emoji} Overall Quality Score: {assessment.overall_score:.1f}/100")
        report.append("")
        
        # Metrics summary
        report.append("📊 Assessment Summary:")
        report.append(f"   Total Metrics Checked: {assessment.total_metrics_checked}")
        report.append(f"   Metrics Passed: {assessment.metrics_passed}")
        report.append(f"   Critical Issues: {assessment.critical_issues}")
        report.append(f"   Warnings: {assessment.warnings}")
        report.append("")
        
        # Critical issues (if any)
        critical_metrics = [m for m in assessment.quality_metrics if not m.passed and m.severity == 'critical']
        if critical_metrics:
            report.append("🚨 Critical Issues:")
            for metric in critical_metrics:
                report.append(f"   ❌ {metric.metric_name}: {metric.details}")
            report.append("")
        
        # Warnings
        warning_metrics = [m for m in assessment.quality_metrics if not m.passed and m.severity == 'warning']
        if warning_metrics:
            report.append("⚠️ Warnings:")
            for metric in warning_metrics:
                report.append(f"   ⚠️ {metric.metric_name}: {metric.details}")
            report.append("")
        
        # Completeness gaps
        if assessment.completeness_gaps:
            report.append("🔍 Identified Gaps:")
            gap_types = defaultdict(list)
            for gap in assessment.completeness_gaps:
                gap_types[gap.gap_type].append(gap)
            
            for gap_type, gaps in gap_types.items():
                report.append(f"   {gap_type.replace('_', ' ').title()}:")
                for gap in gaps:
                    report.append(f"      • {gap.description}")
            report.append("")
        
        # Recommendations
        if assessment.recommendations:
            report.append("💡 Recommendations:")
            for rec in assessment.recommendations:
                report.append(f"   {rec}")
            report.append("")
        
        # Detailed metrics (for passing metrics)
        passing_metrics = [m for m in assessment.quality_metrics if m.passed]
        if passing_metrics:
            report.append("✅ Passed Quality Checks:")
            for metric in passing_metrics:
                report.append(f"   ✅ {metric.metric_name}: {metric.details}")
            report.append("")
        
        return "\n".join(report)

    def save_assessment_results(self, assessment: QualityAssessment, output_path: str):
        """Save complete assessment results to JSON"""
        assessment_data = {
            'assessment_metadata': {
                'assessment_date': datetime.now().isoformat(),
                'overall_score': assessment.overall_score,
                'total_cases_analyzed': len(self.cases_data),
                'thresholds_used': self.QUALITY_THRESHOLDS
            },
            'assessment_summary': asdict(assessment),
            'detailed_metrics': [asdict(metric) for metric in assessment.quality_metrics],
            'completeness_gaps': [asdict(gap) for gap in assessment.completeness_gaps],
            'recommendations': assessment.recommendations
        }
        
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w') as f:
            json.dump(assessment_data, f, indent=2)
        
        logger.info(f"💾 Assessment results saved to: {output_path}")


def main():
    """Main execution function for quality assurance"""
    print("🔍 Quality Assurance and Completeness Verification System")
    print("Assessing Florida appellate plea vacation research quality")
    print("=" * 65)
    
    # Initialize QA engine
    qa_engine = QualityAssuranceEngine()
    
    # Data file paths
    cases_path = "data/florida_appellate_plea_vacation_results.json"
    verification_path = "data/caselaw_verification_results.json"
    citation_path = "data/citation_analysis_results.json"
    
    # Check if main data exists
    if not Path(cases_path).exists():
        print(f"❌ Main case data not found: {cases_path}")
        print("Please run florida_appellate_exhaustive_search.py first.")
        return False
    
    try:
        # Load research data
        print("📚 Loading research data...")
        qa_engine.load_research_data(
            cases_path=cases_path,
            verification_path=verification_path if Path(verification_path).exists() else None,
            citation_path=citation_path if Path(citation_path).exists() else None
        )
        
        # Run comprehensive assessment
        print("🔍 Running quality assessment...")
        assessment = qa_engine.run_complete_assessment()
        
        # Generate report
        report = qa_engine.generate_assessment_report(assessment)
        print("\n" + report)
        
        # Save results
        output_path = "data/quality_assessment_results.json"
        qa_engine.save_assessment_results(assessment, output_path)
        
        report_path = "data/quality_assessment_report.txt"
        with open(report_path, 'w') as f:
            f.write(report)
        
        print(f"\n💾 Assessment results saved to: {output_path}")
        print(f"📊 Assessment report saved to: {report_path}")
        
        # Final recommendation
        if assessment.overall_score >= 80:
            print("\n🎉 Research quality meets high standards!")
        elif assessment.overall_score >= 60:
            print("\n✅ Research quality is acceptable with room for improvement.")
        else:
            print("\n⚠️ Research quality needs significant improvement before use.")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Quality assessment failed: {e}")
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)