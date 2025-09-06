#!/usr/bin/env python3
"""
Florida Appellate Court Exhaustive Search System

Comprehensive search tool for Florida Supreme Court and all 6 DCAs
regarding plea vacation standards using only open access sources.

Focus: "What legal standard applies when the State moves to vacate a plea?"

Sources:
- CourtListener.com API (primary)
- Case.law Harvard CAP (verification) 
- Google Scholar Legal (secondary)

Constraints:
- Open access only (no Westlaw, Lexis, Bloomberg)
- No Florida court websites (ethical considerations)
"""

import json
import requests
import time
import sys
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Set, Optional, Tuple
from dataclasses import dataclass, asdict
import logging
from urllib.parse import quote_plus
import re

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('florida_appellate_search.log'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)

@dataclass
class FloridaCaseResult:
    """Structure for Florida appellate case results"""
    case_id: str
    title: str
    citation: str
    court: str
    date_filed: str
    url: str
    full_text: str
    search_terms_matched: List[str]
    relevance_score: float
    source: str  # 'courtlistener', 'caselaw', 'scholar'

@dataclass
class SearchStats:
    """Track search statistics"""
    total_searches: int = 0
    total_results: int = 0
    unique_cases: int = 0
    court_breakdown: Dict[str, int] = None
    date_range: Dict[str, str] = None
    search_time_seconds: float = 0.0

    def __post_init__(self):
        if self.court_breakdown is None:
            self.court_breakdown = {}
        if self.date_range is None:
            self.date_range = {"earliest": None, "latest": None}

class FloridaAppellateSearcher:
    """Exhaustive Florida appellate court searcher using open access sources"""
    
    # Florida appellate court codes for CourtListener
    FLORIDA_COURTS = {
        'fla': 'Florida Supreme Court',
        'fla-1dca': '1st District Court of Appeal', 
        'fla-2dca': '2nd District Court of Appeal',
        'fla-3dca': '3rd District Court of Appeal', 
        'fla-4dca': '4th District Court of Appeal',
        'fla-5dca': '5th District Court of Appeal',
        'fla-6dca': '6th District Court of Appeal'
    }
    
    # Core search terms for plea vacation
    SEARCH_TERMS = {
        'primary': [
            'vacate plea',
            'vacate guilty plea', 
            'vacate no contest plea',
            'withdraw plea',
            'withdraw guilty plea',
            'set aside plea'
        ],
        'standards': [
            'manifest injustice',
            'good cause',
            'involuntary plea',
            'ineffective assistance of counsel'
        ],
        'rules': [
            'Rule 3.170',
            'Rule 3.850', 
            'Rule 9.140',
            'Florida Rule of Criminal Procedure 3.170',
            'Florida Rule of Criminal Procedure 3.850'
        ],
        'state_initiated': [
            'State move to vacate',
            'State motion to vacate',
            'State moves to vacate plea',
            'prosecution vacate plea'
        ]
    }
    
    def __init__(self, api_token: Optional[str] = None):
        """Initialize with optional CourtListener API token"""
        self.api_token = api_token
        self.session = requests.Session()
        
        if api_token:
            self.session.headers.update({
                'Authorization': f'Token {api_token}',
                'User-Agent': 'Florida-Legal-Research/1.0'
            })
        
        self.results: List[FloridaCaseResult] = []
        self.stats = SearchStats()
        self.seen_cases: Set[str] = set()  # Prevent duplicates
        
        # Rate limiting
        self.last_request_time = 0
        self.min_request_interval = 1.0  # 1 second between requests
        
        logger.info("Florida Appellate Searcher initialized")
        logger.info(f"Target courts: {list(self.FLORIDA_COURTS.values())}")

    def _rate_limit(self):
        """Implement rate limiting for API calls"""
        current_time = time.time()
        time_since_last = current_time - self.last_request_time
        
        if time_since_last < self.min_request_interval:
            sleep_time = self.min_request_interval - time_since_last
            time.sleep(sleep_time)
            
        self.last_request_time = time.time()

    def _calculate_relevance_score(self, case_text: str, matched_terms: List[str]) -> float:
        """Calculate relevance score based on term frequency and placement"""
        if not case_text or not matched_terms:
            return 0.0
            
        case_lower = case_text.lower()
        score = 0.0
        
        # Base score for each matched term
        for term in matched_terms:
            term_lower = term.lower()
            occurrences = case_lower.count(term_lower)
            
            # Weight different term categories
            if term in self.SEARCH_TERMS['state_initiated']:
                score += occurrences * 10.0  # Highest weight for state-initiated
            elif term in self.SEARCH_TERMS['primary']:
                score += occurrences * 5.0
            elif term in self.SEARCH_TERMS['standards']:
                score += occurrences * 3.0
            elif term in self.SEARCH_TERMS['rules']:
                score += occurrences * 2.0
            else:
                score += occurrences * 1.0
        
        # Bonus for multiple term categories
        categories_matched = 0
        for category, terms in self.SEARCH_TERMS.items():
            if any(term in matched_terms for term in terms):
                categories_matched += 1
        
        if categories_matched > 1:
            score *= (1 + 0.5 * (categories_matched - 1))
            
        return round(score, 2)

    def search_courtlistener(self, search_term: str, court_code: str, 
                           start_date: str = "1950-01-01", 
                           end_date: str = "2024-12-31") -> List[Dict]:
        """Search CourtListener for specific term and court"""
        self._rate_limit()
        
        url = "https://www.courtlistener.com/api/rest/v4/search/"
        params = {
            'type': 'o',  # opinions
            'q': search_term,
            'court': court_code,
            'filed_after': start_date,
            'filed_before': end_date,
            'order_by': 'dateFiled',
            'format': 'json'
        }
        
        try:
            logger.info(f"Searching CourtListener: '{search_term}' in {court_code}")
            response = self.session.get(url, params=params, timeout=30)
            response.raise_for_status()
            
            data = response.json()
            results = data.get('results', [])
            
            logger.info(f"Found {len(results)} results for '{search_term}' in {court_code}")
            self.stats.total_searches += 1
            self.stats.total_results += len(results)
            
            return results
            
        except requests.exceptions.RequestException as e:
            logger.error(f"CourtListener search failed for '{search_term}': {e}")
            return []

    def get_case_full_text(self, case_url: str) -> str:
        """Fetch full text of case from CourtListener"""
        if not case_url:
            return ""
            
        self._rate_limit()
        
        try:
            response = self.session.get(case_url, timeout=30)
            response.raise_for_status()
            
            # Extract full text from the response
            data = response.json()
            full_text = ""
            
            if 'plain_text' in data:
                full_text = data['plain_text'] or ""
            elif 'html' in data:
                # Basic HTML stripping - would need more sophisticated parsing
                html_content = data['html'] or ""
                full_text = re.sub(r'<[^>]+>', ' ', html_content)
                full_text = re.sub(r'\s+', ' ', full_text).strip()
                
            return full_text
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to fetch case text from {case_url}: {e}")
            return ""

    def process_courtlistener_results(self, results: List[Dict], search_term: str) -> List[FloridaCaseResult]:
        """Process raw CourtListener results into structured case objects"""
        cases = []
        
        for result in results:
            try:
                case_id = str(result.get('id', ''))
                
                # Skip duplicates
                if case_id in self.seen_cases:
                    continue
                    
                self.seen_cases.add(case_id)
                
                # Extract basic case information
                title = result.get('caseName', '') or result.get('case_name', '')
                citation = result.get('citation', '') or result.get('neutralCitation', '')
                court_code = result.get('court', '')
                court_name = self.FLORIDA_COURTS.get(court_code, court_code)
                date_filed = result.get('dateFiled', '') or result.get('date_filed', '')
                
                # Get case URL for full text
                case_url = result.get('absolute_url', '')
                if case_url and not case_url.startswith('http'):
                    case_url = f"https://www.courtlistener.com{case_url}"
                
                # Fetch full text
                full_text = self.get_case_full_text(case_url)
                
                # Find matched terms
                matched_terms = []
                text_to_search = f"{title} {full_text}".lower()
                
                for category, terms in self.SEARCH_TERMS.items():
                    for term in terms:
                        if term.lower() in text_to_search:
                            matched_terms.append(term)
                
                # Calculate relevance
                relevance_score = self._calculate_relevance_score(full_text, matched_terms)
                
                # Only include cases with actual relevance
                if relevance_score > 0 or search_term.lower() in text_to_search:
                    case = FloridaCaseResult(
                        case_id=case_id,
                        title=title,
                        citation=citation,
                        court=court_name,
                        date_filed=date_filed,
                        url=case_url,
                        full_text=full_text,
                        search_terms_matched=matched_terms,
                        relevance_score=relevance_score,
                        source='courtlistener'
                    )
                    
                    cases.append(case)
                    logger.debug(f"Added case: {title[:50]}... (Score: {relevance_score})")
                    
            except Exception as e:
                logger.error(f"Error processing CourtListener result: {e}")
                continue
        
        return cases

    def execute_systematic_search(self) -> List[FloridaCaseResult]:
        """Execute systematic search across all Florida appellate courts"""
        logger.info("🚀 Starting systematic Florida appellate court search")
        logger.info("=" * 60)
        
        start_time = time.time()
        all_cases = []
        
        # Search each court with each search term combination
        for court_code, court_name in self.FLORIDA_COURTS.items():
            logger.info(f"\n📍 Searching {court_name} ({court_code})")
            
            court_cases = []
            
            # Primary terms
            for term in self.SEARCH_TERMS['primary']:
                results = self.search_courtlistener(term, court_code)
                processed = self.process_courtlistener_results(results, term)
                court_cases.extend(processed)
                
                # Rate limiting
                time.sleep(0.5)
            
            # Boolean combinations for state-initiated vacation
            state_combinations = [
                '"State move to vacate" AND plea',
                '"State motion to vacate" AND plea',
                'prosecution AND "vacate plea"',
                'State AND "withdraw plea"'
            ]
            
            for combination in state_combinations:
                results = self.search_courtlistener(combination, court_code)
                processed = self.process_courtlistener_results(results, combination)
                court_cases.extend(processed)
                
                time.sleep(0.5)
            
            # Rules-based searches
            for rule in self.SEARCH_TERMS['rules']:
                rule_query = f'"{rule}" AND (vacate OR withdraw) AND plea'
                results = self.search_courtlistener(rule_query, court_code)
                processed = self.process_courtlistener_results(results, rule_query)
                court_cases.extend(processed)
                
                time.sleep(0.5)
            
            logger.info(f"✅ {court_name}: Found {len(court_cases)} unique cases")
            all_cases.extend(court_cases)
            
            # Update court breakdown stats
            if court_name not in self.stats.court_breakdown:
                self.stats.court_breakdown[court_name] = 0
            self.stats.court_breakdown[court_name] += len(court_cases)
        
        # Remove final duplicates and sort by relevance
        unique_cases = {}
        for case in all_cases:
            if case.case_id not in unique_cases:
                unique_cases[case.case_id] = case
            else:
                # Keep the one with higher relevance score
                existing = unique_cases[case.case_id]
                if case.relevance_score > existing.relevance_score:
                    unique_cases[case.case_id] = case
        
        final_cases = list(unique_cases.values())
        final_cases.sort(key=lambda x: x.relevance_score, reverse=True)
        
        # Update final stats
        self.stats.unique_cases = len(final_cases)
        self.stats.search_time_seconds = round(time.time() - start_time, 2)
        
        logger.info(f"\n🎯 Search Complete!")
        logger.info(f"   Total unique cases found: {len(final_cases)}")
        logger.info(f"   Search time: {self.stats.search_time_seconds} seconds")
        logger.info(f"   Court breakdown: {self.stats.court_breakdown}")
        
        self.results = final_cases
        return final_cases

    def save_results(self, output_path: str):
        """Save search results to JSON file"""
        output_data = {
            'search_metadata': {
                'search_date': datetime.now().isoformat(),
                'search_query': 'Florida appellate plea vacation standards',
                'courts_searched': list(self.FLORIDA_COURTS.values()),
                'search_terms_used': self.SEARCH_TERMS,
                'total_cases_found': len(self.results),
                'statistics': asdict(self.stats)
            },
            'cases': [asdict(case) for case in self.results]
        }
        
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w') as f:
            json.dump(output_data, f, indent=2)
        
        logger.info(f"💾 Results saved to: {output_path}")

    def generate_report(self) -> str:
        """Generate summary report of search results"""
        if not self.results:
            return "No search results to report."
        
        report = ["Florida Appellate Court Plea Vacation Search Report"]
        report.append("=" * 60)
        report.append("")
        
        # Summary statistics
        report.append(f"📊 Search Summary:")
        report.append(f"   Total Cases Found: {len(self.results)}")
        report.append(f"   Courts Searched: {len(self.FLORIDA_COURTS)}")
        report.append(f"   Search Time: {self.stats.search_time_seconds}s")
        report.append("")
        
        # Court breakdown
        report.append("🏛️ Cases by Court:")
        for court, count in sorted(self.stats.court_breakdown.items()):
            report.append(f"   {court}: {count} cases")
        report.append("")
        
        # Top relevance cases
        report.append("🎯 Top 10 Most Relevant Cases:")
        for i, case in enumerate(self.results[:10], 1):
            report.append(f"   {i}. {case.title}")
            report.append(f"      {case.citation} ({case.court})")
            report.append(f"      Relevance: {case.relevance_score}")
            report.append(f"      Terms matched: {', '.join(case.search_terms_matched)}")
            report.append("")
        
        return "\n".join(report)


def main():
    """Main execution function"""
    print("🔍 Florida Appellate Court Exhaustive Search System")
    print("Focus: What legal standard applies when the State moves to vacate a plea?")
    print("=" * 70)
    
    # Initialize searcher
    # Note: Add your CourtListener API token here for better rate limits
    api_token = None  # Replace with actual token if available
    searcher = FloridaAppellateSearcher(api_token=api_token)
    
    try:
        # Execute systematic search
        results = searcher.execute_systematic_search()
        
        # Save results
        output_path = "data/florida_appellate_plea_vacation_results.json"
        searcher.save_results(output_path)
        
        # Generate and display report
        report = searcher.generate_report()
        print("\n" + report)
        
        # Save report to file
        report_path = "data/florida_appellate_search_report.txt"
        Path(report_path).parent.mkdir(parents=True, exist_ok=True)
        with open(report_path, 'w') as f:
            f.write(report)
        
        print(f"\n💾 Detailed report saved to: {report_path}")
        print(f"📊 Full results saved to: {output_path}")
        
        return True
        
    except KeyboardInterrupt:
        logger.info("\n🛑 Search interrupted by user")
        return False
    except Exception as e:
        logger.error(f"❌ Search failed: {e}")
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)