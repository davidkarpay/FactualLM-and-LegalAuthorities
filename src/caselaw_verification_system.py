#!/usr/bin/env python3
"""
Case.law Verification and Cross-Referencing System

Complements CourtListener searches by verifying results against Harvard's
Caselaw Access Project and finding additional cases not in CourtListener.

Used for Florida appellate court plea vacation standard research.
"""

import json
import requests
import time
import re
import logging
from pathlib import Path
from typing import Dict, List, Set, Optional, Tuple
from dataclasses import dataclass, asdict
from datetime import datetime
import difflib

logger = logging.getLogger(__name__)

@dataclass
class CaselawResult:
    """Structure for Case.law verification results"""
    case_id: str
    title: str
    citation: str
    court: str
    date_decided: str
    url: str
    full_text: str
    verification_status: str  # 'verified', 'new_find', 'discrepancy'
    courtlistener_match_id: Optional[str] = None
    similarity_score: float = 0.0

class CaselawVerificationSystem:
    """Verification system using Harvard's Caselaw Access Project"""
    
    # Florida court names in CAP format
    FLORIDA_COURTS_CAP = {
        'florida-supreme-court': 'Florida Supreme Court',
        'florida-1st-dca': '1st District Court of Appeal',
        'florida-2nd-dca': '2nd District Court of Appeal', 
        'florida-3rd-dca': '3rd District Court of Appeal',
        'florida-4th-dca': '4th District Court of Appeal',
        'florida-5th-dca': '5th District Court of Appeal',
        'florida-6th-dca': '6th District Court of Appeal'
    }
    
    # Base URLs for CAP access
    CAP_API_BASE = "https://api.case.law/v1"
    CAP_BULK_BASE = "https://static.case.law/bulk"
    
    def __init__(self, api_token: Optional[str] = None):
        """Initialize CAP verification system"""
        self.api_token = api_token
        self.session = requests.Session()
        
        if api_token:
            self.session.headers.update({
                'Authorization': f'Token {api_token}'
            })
        
        self.session.headers.update({
            'User-Agent': 'Florida-Legal-Research-Verification/1.0'
        })
        
        self.results: List[CaselawResult] = []
        self.verification_stats = {
            'verified_cases': 0,
            'new_cases_found': 0,
            'discrepancies': 0,
            'api_calls_made': 0
        }
        
        # Rate limiting
        self.last_request_time = 0
        self.min_request_interval = 2.0  # 2 seconds for CAP
        
        logger.info("Case.law verification system initialized")

    def _rate_limit(self):
        """Rate limiting for CAP API calls"""
        current_time = time.time()
        time_since_last = current_time - self.last_request_time
        
        if time_since_last < self.min_request_interval:
            sleep_time = self.min_request_interval - time_since_last
            time.sleep(sleep_time)
            
        self.last_request_time = time.time()

    def _normalize_citation(self, citation: str) -> str:
        """Normalize citation format for comparison"""
        if not citation:
            return ""
        
        # Remove extra whitespace and normalize formatting
        citation = re.sub(r'\s+', ' ', citation.strip())
        
        # Common Florida citation patterns
        # e.g., "123 So. 3d 456 (Fla. 1st DCA 2020)"
        # Normalize reporter abbreviations
        citation = re.sub(r'\bSo\.\s*3d\b', 'So. 3d', citation)
        citation = re.sub(r'\bSo\.\s*2d\b', 'So. 2d', citation)
        citation = re.sub(r'\bFla\.\s*(\d+[a-z]*)\s*DCA\b', r'Fla. \1 DCA', citation)
        
        return citation

    def _calculate_similarity(self, text1: str, text2: str) -> float:
        """Calculate text similarity between two cases"""
        if not text1 or not text2:
            return 0.0
        
        # Normalize texts
        text1_norm = re.sub(r'\s+', ' ', text1.strip().lower())
        text2_norm = re.sub(r'\s+', ' ', text2.strip().lower())
        
        # Use difflib for similarity calculation
        similarity = difflib.SequenceMatcher(None, text1_norm, text2_norm).ratio()
        return round(similarity, 3)

    def search_cap_api(self, query: str, court: str = None, 
                       jurisdiction: str = "fla") -> List[Dict]:
        """Search Case.law API for cases"""
        self._rate_limit()
        self.verification_stats['api_calls_made'] += 1
        
        url = f"{self.CAP_API_BASE}/cases/"
        params = {
            'search': query,
            'jurisdiction': jurisdiction,
            'ordering': '-decision_date'
        }
        
        if court:
            params['court'] = court
        
        try:
            logger.info(f"Searching CAP API: '{query}' in {court or 'all FL courts'}")
            response = self.session.get(url, params=params, timeout=30)
            response.raise_for_status()
            
            data = response.json()
            results = data.get('results', [])
            
            logger.info(f"CAP API returned {len(results)} results")
            return results
            
        except requests.exceptions.RequestException as e:
            logger.error(f"CAP API search failed: {e}")
            return []

    def get_case_full_text_cap(self, case_id: str) -> str:
        """Fetch full case text from CAP"""
        self._rate_limit()
        self.verification_stats['api_calls_made'] += 1
        
        url = f"{self.CAP_API_BASE}/cases/{case_id}/"
        
        try:
            response = self.session.get(url, timeout=30)
            response.raise_for_status()
            
            data = response.json()
            
            # CAP stores full text in different fields
            full_text = ""
            if 'casebody' in data and 'data' in data['casebody']:
                casebody = data['casebody']['data']
                if isinstance(casebody, dict):
                    # Extract text from opinions
                    if 'opinions' in casebody:
                        for opinion in casebody['opinions']:
                            if 'text' in opinion:
                                full_text += opinion['text'] + "\n\n"
                    # Extract other text content
                    for key in ['attorneys', 'corrections', 'head_matter']:
                        if key in casebody and isinstance(casebody[key], str):
                            full_text += casebody[key] + "\n"
                elif isinstance(casebody, str):
                    full_text = casebody
            
            return full_text.strip()
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to fetch CAP case text: {e}")
            return ""

    def verify_courtlistener_case(self, cl_case: Dict) -> Optional[CaselawResult]:
        """Verify a CourtListener case against CAP"""
        case_title = cl_case.get('caseName', '') or cl_case.get('title', '')
        case_citation = cl_case.get('citation', '')
        
        if not case_title:
            return None
        
        logger.debug(f"Verifying: {case_title}")
        
        # Search CAP for this case
        search_queries = [
            case_title,
            case_citation if case_citation else case_title,
            f'"{case_title}"'
        ]
        
        best_match = None
        best_similarity = 0.0
        
        for query in search_queries:
            if not query:
                continue
                
            cap_results = self.search_cap_api(query)
            
            for cap_case in cap_results:
                cap_title = cap_case.get('name', '') or cap_case.get('name_abbreviation', '')
                cap_citation = cap_case.get('citations', [])
                
                if isinstance(cap_citation, list) and cap_citation:
                    cap_citation = cap_citation[0].get('cite', '')
                
                # Calculate title similarity
                title_similarity = self._calculate_similarity(case_title, cap_title)
                
                # Citation match gives bonus
                citation_match = False
                if case_citation and cap_citation:
                    norm_cl_cite = self._normalize_citation(case_citation)
                    norm_cap_cite = self._normalize_citation(cap_citation)
                    citation_match = norm_cl_cite in norm_cap_cite or norm_cap_cite in norm_cl_cite
                
                # Combined similarity score
                combined_score = title_similarity
                if citation_match:
                    combined_score = min(1.0, combined_score + 0.3)
                
                if combined_score > best_similarity and combined_score > 0.7:  # Threshold for match
                    best_similarity = combined_score
                    best_match = cap_case
            
            # Stop searching if we found a good match
            if best_match and best_similarity > 0.9:
                break
        
        if best_match:
            # Create verification result
            cap_id = str(best_match.get('id', ''))
            cap_title = best_match.get('name', '')
            cap_citation = ""
            
            if 'citations' in best_match and best_match['citations']:
                cap_citation = best_match['citations'][0].get('cite', '')
            
            cap_court = best_match.get('court', {}).get('name', '')
            cap_date = best_match.get('decision_date', '')
            cap_url = best_match.get('url', '')
            
            # Get full text
            cap_full_text = self.get_case_full_text_cap(cap_id)
            
            # Determine verification status
            status = 'verified' if best_similarity > 0.9 else 'discrepancy'
            
            result = CaselawResult(
                case_id=cap_id,
                title=cap_title,
                citation=cap_citation,
                court=cap_court,
                date_decided=cap_date,
                url=cap_url,
                full_text=cap_full_text,
                verification_status=status,
                courtlistener_match_id=cl_case.get('id', ''),
                similarity_score=best_similarity
            )
            
            if status == 'verified':
                self.verification_stats['verified_cases'] += 1
            else:
                self.verification_stats['discrepancies'] += 1
                
            return result
        
        return None

    def search_additional_cases_cap(self, search_terms: List[str]) -> List[CaselawResult]:
        """Search CAP for additional cases not found in CourtListener"""
        additional_cases = []
        
        plea_terms = [
            '"vacate plea" Florida',
            '"withdraw plea" Florida appellate',
            '"manifest injustice" plea Florida',
            '"Rule 3.170" Florida',
            '"State move to vacate" plea',
            'Florida plea vacation appellate'
        ]
        
        for term in plea_terms:
            logger.info(f"Searching CAP for additional cases: {term}")
            
            cap_results = self.search_cap_api(term)
            
            for cap_case in cap_results:
                cap_id = str(cap_case.get('id', ''))
                
                # Skip if we already have this case
                if any(result.case_id == cap_id for result in self.results):
                    continue
                
                # Extract case information
                cap_title = cap_case.get('name', '')
                cap_citation = ""
                
                if 'citations' in cap_case and cap_case['citations']:
                    cap_citation = cap_case['citations'][0].get('cite', '')
                
                cap_court = cap_case.get('court', {}).get('name', '')
                cap_date = cap_case.get('decision_date', '')
                cap_url = cap_case.get('url', '')
                
                # Only include Florida appellate courts
                if not any(fl_court.lower() in cap_court.lower() 
                          for fl_court in self.FLORIDA_COURTS_CAP.values()):
                    continue
                
                # Get full text and check relevance
                cap_full_text = self.get_case_full_text_cap(cap_id)
                
                # Basic relevance check
                text_to_check = f"{cap_title} {cap_full_text}".lower()
                if not any(relevance_term in text_to_check 
                          for relevance_term in ['vacate', 'withdraw', 'plea', 'manifest injustice']):
                    continue
                
                result = CaselawResult(
                    case_id=cap_id,
                    title=cap_title,
                    citation=cap_citation,
                    court=cap_court,
                    date_decided=cap_date,
                    url=cap_url,
                    full_text=cap_full_text,
                    verification_status='new_find',
                    courtlistener_match_id=None,
                    similarity_score=0.0
                )
                
                additional_cases.append(result)
                self.verification_stats['new_cases_found'] += 1
                
                logger.info(f"Found additional case: {cap_title}")
        
        return additional_cases

    def verify_courtlistener_results(self, courtlistener_results_path: str) -> Dict:
        """Verify CourtListener results against CAP and find additional cases"""
        logger.info("🔍 Starting Case.law verification process")
        
        # Load CourtListener results
        if not Path(courtlistener_results_path).exists():
            logger.error(f"CourtListener results file not found: {courtlistener_results_path}")
            return {}
        
        with open(courtlistener_results_path, 'r') as f:
            cl_data = json.load(f)
        
        cl_cases = cl_data.get('cases', [])
        logger.info(f"Loaded {len(cl_cases)} CourtListener cases for verification")
        
        # Verify each CourtListener case
        verified_results = []
        for i, cl_case in enumerate(cl_cases, 1):
            logger.info(f"Verifying case {i}/{len(cl_cases)}: {cl_case.get('title', 'Unknown')}")
            
            verification_result = self.verify_courtlistener_case(cl_case)
            if verification_result:
                verified_results.append(verification_result)
            
            # Rate limiting
            time.sleep(0.5)
        
        self.results.extend(verified_results)
        
        # Search for additional cases in CAP
        logger.info("🔎 Searching for additional cases in CAP not found in CourtListener")
        additional_cases = self.search_additional_cases_cap([])
        self.results.extend(additional_cases)
        
        # Generate verification report
        verification_report = {
            'verification_summary': {
                'courtlistener_cases_checked': len(cl_cases),
                'verified_matches': self.verification_stats['verified_cases'],
                'discrepancies_found': self.verification_stats['discrepancies'],
                'new_cases_found': self.verification_stats['new_cases_found'],
                'total_api_calls': self.verification_stats['api_calls_made'],
                'verification_date': datetime.now().isoformat()
            },
            'verified_cases': [asdict(result) for result in self.results]
        }
        
        return verification_report

    def save_verification_results(self, output_path: str, verification_data: Dict):
        """Save verification results to file"""
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w') as f:
            json.dump(verification_data, f, indent=2)
        
        logger.info(f"💾 Verification results saved to: {output_path}")

    def generate_verification_report(self) -> str:
        """Generate human-readable verification report"""
        report = ["Case.law Verification Report"]
        report.append("=" * 40)
        report.append("")
        
        report.append(f"📊 Verification Statistics:")
        report.append(f"   Cases Verified: {self.verification_stats['verified_cases']}")
        report.append(f"   New Cases Found: {self.verification_stats['new_cases_found']}")
        report.append(f"   Discrepancies: {self.verification_stats['discrepancies']}")
        report.append(f"   Total API Calls: {self.verification_stats['api_calls_made']}")
        report.append("")
        
        if self.results:
            # Show verification status breakdown
            status_counts = {}
            for result in self.results:
                status = result.verification_status
                status_counts[status] = status_counts.get(status, 0) + 1
            
            report.append("📈 Verification Status Breakdown:")
            for status, count in status_counts.items():
                report.append(f"   {status}: {count} cases")
            report.append("")
            
            # Show top discrepancies (if any)
            discrepancies = [r for r in self.results if r.verification_status == 'discrepancy']
            if discrepancies:
                report.append("⚠️ Cases with Discrepancies:")
                for disc in discrepancies[:5]:  # Top 5
                    report.append(f"   • {disc.title}")
                    report.append(f"     Similarity: {disc.similarity_score}")
                    report.append(f"     CAP Citation: {disc.citation}")
                report.append("")
            
            # Show new finds
            new_finds = [r for r in self.results if r.verification_status == 'new_find']
            if new_finds:
                report.append("🆕 New Cases Found in CAP:")
                for new_case in new_finds[:10]:  # Top 10
                    report.append(f"   • {new_case.title}")
                    report.append(f"     {new_case.citation} ({new_case.court})")
                report.append("")
        
        return "\n".join(report)


def main():
    """Main execution for verification system"""
    print("🔍 Case.law Verification System")
    print("Verifying CourtListener results against Harvard CAP")
    print("=" * 50)
    
    # Initialize verification system
    verifier = CaselawVerificationSystem()
    
    # Path to CourtListener results
    cl_results_path = "data/florida_appellate_plea_vacation_results.json"
    
    if not Path(cl_results_path).exists():
        print(f"❌ CourtListener results not found at: {cl_results_path}")
        print("Please run florida_appellate_exhaustive_search.py first.")
        return False
    
    try:
        # Run verification
        verification_data = verifier.verify_courtlistener_results(cl_results_path)
        
        # Save results
        output_path = "data/caselaw_verification_results.json"
        verifier.save_verification_results(output_path, verification_data)
        
        # Generate and display report
        report = verifier.generate_verification_report()
        print(report)
        
        # Save report
        report_path = "data/caselaw_verification_report.txt"
        with open(report_path, 'w') as f:
            f.write(report)
        
        print(f"\n💾 Verification report saved to: {report_path}")
        print(f"📊 Full verification data saved to: {output_path}")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Verification failed: {e}")
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)