#!/usr/bin/env python3
"""
CourtListener API Harvester for Florida Criminal Procedure Rules

This module provides secure, rate-limited access to CourtListener's API
for harvesting Florida court decisions related to Criminal Procedure Rules.
Ensures strict filtering to include only Florida state courts (Supreme Court + DCAs).
"""

import os
import json
import time
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional, Set, Tuple
from dataclasses import dataclass, asdict
import requests
from urllib.parse import urljoin, urlparse

# Try to import dotenv for optional .env file support
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


@dataclass
class CourtInfo:
    """Information about a court from CourtListener."""
    id: str
    full_name: str
    short_name: str
    jurisdiction: str
    position: float
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    url: Optional[str] = None


@dataclass
class CriminalRuleQuery:
    """Represents a search query for a specific criminal procedure rule."""
    rule_number: str
    rule_title: str
    priority: int  # 1=high, 2=medium, 3=low
    search_variations: List[str]
    expected_volume: str  # "high", "medium", "low"


@dataclass
class OpinionResult:
    """Represents a court opinion from CourtListener."""
    id: str
    court_id: str
    court_name: str
    case_name: str
    date_filed: str
    citation: str
    url: str
    text: str
    rule_references: List[str]
    metadata: Dict[str, Any]


class CourtListenerHarvester:
    """Secure harvester for Florida court decisions via CourtListener API."""
    
    def __init__(self, output_dir: Path = Path("data/courtlistener")):
        # Secure API configuration
        self.api_token = os.getenv('COURTLISTENER_API_TOKEN')
        if not self.api_token:
            raise ValueError(
                "COURTLISTENER_API_TOKEN environment variable not set. "
                "Please set it with: export COURTLISTENER_API_TOKEN='your-token-here'"
            )
        
        # API configuration
        self.api_base = "https://www.courtlistener.com/api/rest/v4/"
        self.headers = {
            'Authorization': f'Token {self.api_token}',
            'User-Agent': 'Florida Legal AI Research Bot - contact@yourproject.com'
        }
        
        # Rate limiting (conservative)
        self.rate_limit = 4500  # requests per hour
        self.request_delay = 0.8  # seconds between requests
        self.last_request_time = 0.0
        
        # Setup directories
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True, parents=True)
        
        # Setup logging
        self._setup_logging()
        
        # Florida court data
        self.florida_courts: Dict[str, CourtInfo] = {}
        self.federal_court_patterns = {'flsd', 'flmd', 'flnd', 'ca11'}  # Exclude these
        
        # Criminal procedure rules data
        self.criminal_rules = self._load_criminal_rules()
        
        # Progress tracking
        self.progress_file = self.output_dir / "harvest_progress.json"
        self.progress_data = self._load_progress()
        
        self.logger.info("CourtListener Harvester initialized successfully")
        self.logger.info(f"Rate limit: {self.rate_limit} requests/hour")
        self.logger.info(f"Output directory: {self.output_dir}")
    
    def _setup_logging(self):
        """Setup secure logging (no API tokens logged)."""
        log_file = self.output_dir / "harvest.log"
        
        # Create logger
        self.logger = logging.getLogger('courtlistener_harvester')
        self.logger.setLevel(logging.INFO)
        
        # Create handlers
        file_handler = logging.FileHandler(log_file)
        console_handler = logging.StreamHandler()
        
        # Create formatter
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        file_handler.setFormatter(formatter)
        console_handler.setFormatter(formatter)
        
        # Add handlers
        self.logger.addHandler(file_handler)
        self.logger.addHandler(console_handler)
    
    def _rate_limit_delay(self):
        """Enforce rate limiting with delay."""
        current_time = time.time()
        time_since_last = current_time - self.last_request_time
        
        if time_since_last < self.request_delay:
            sleep_time = self.request_delay - time_since_last
            time.sleep(sleep_time)
        
        self.last_request_time = time.time()
    
    def _make_request(self, endpoint: str, params: Dict = None) -> Dict:
        """Make a rate-limited request to CourtListener API."""
        self._rate_limit_delay()
        
        url = urljoin(self.api_base, endpoint)
        
        try:
            self.logger.debug(f"Making request to: {endpoint}")
            response = requests.get(url, headers=self.headers, params=params, timeout=30)
            response.raise_for_status()
            
            return response.json()
            
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 429:  # Rate limited
                self.logger.warning("Rate limited. Waiting 60 seconds...")
                time.sleep(60)
                return self._make_request(endpoint, params)  # Retry
            else:
                self.logger.error(f"HTTP error {e.response.status_code}: {e}")
                raise
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Request error: {e}")
            raise
    
    def discover_florida_courts(self) -> Dict[str, CourtInfo]:
        """Discover and validate Florida court identifiers."""
        self.logger.info("Discovering Florida courts...")
        
        # Get state courts - jurisdiction "S" for state courts
        courts_data = self._make_request("courts/", {"jurisdiction": "S"})
        
        florida_courts = {}
        
        # Process results
        for court_data in courts_data.get('results', []):
            court_id = court_data.get('id', '').lower()
            full_name = court_data.get('full_name', '').lower()
            jurisdiction = court_data.get('jurisdiction', '')
            
            # Check if this is a Florida state court
            is_florida_supreme = 'florida' in full_name and 'supreme' in full_name
            is_florida_dca = ('florida' in full_name and 
                            ('district' in full_name or 'appellate' in full_name))
            
            # Exclude federal courts
            if court_id in self.federal_court_patterns:
                self.logger.debug(f"Excluding federal court: {court_id}")
                continue
            
            if is_florida_supreme or is_florida_dca:
                court_info = CourtInfo(
                    id=court_data.get('id'),
                    full_name=court_data.get('full_name'),
                    short_name=court_data.get('short_name', ''),
                    jurisdiction=jurisdiction,
                    position=court_data.get('position', 0),
                    start_date=court_data.get('start_date'),
                    end_date=court_data.get('end_date'),
                    url=court_data.get('url')
                )
                
                florida_courts[court_info.id] = court_info
                self.logger.info(f"Found Florida court: {court_info.id} - {court_info.full_name}")
        
        # Handle pagination if needed
        while courts_data.get('next'):
            courts_data = self._make_request(courts_data['next'].replace(self.api_base, ''))
            # Process additional pages...
        
        if not florida_courts:
            # Fallback: try alternative discovery method
            self.logger.warning("No Florida courts found via jurisdiction filter. Trying alternative...")
            florida_courts = self._discover_courts_alternative()
        
        self.florida_courts = florida_courts
        self.logger.info(f"Discovered {len(florida_courts)} Florida courts")
        
        # Save court information
        courts_file = self.output_dir / "florida_courts.json"
        with open(courts_file, 'w') as f:
            json.dump({cid: asdict(court) for cid, court in florida_courts.items()}, 
                     f, indent=2)
        
        return florida_courts
    
    def _discover_courts_alternative(self) -> Dict[str, CourtInfo]:
        """Alternative court discovery method using search patterns."""
        florida_courts = {}
        
        # Known patterns for Florida appellate courts
        florida_patterns = [
            'fla',          # Florida Supreme Court (likely)
            'flasupct',     # Florida Supreme Court (alternative)
            'fla1stdca',    # 1st DCA
            'fla2nddca',    # 2nd DCA
            'fla3rddca',    # 3rd DCA
            'fla4thdca',    # 4th DCA
            'fla5thdca',    # 5th DCA
            'fla6thdca',    # 6th DCA
        ]
        
        for pattern in florida_patterns:
            try:
                court_data = self._make_request(f"courts/{pattern}/")
                
                court_info = CourtInfo(
                    id=court_data.get('id'),
                    full_name=court_data.get('full_name'),
                    short_name=court_data.get('short_name', ''),
                    jurisdiction=court_data.get('jurisdiction', ''),
                    position=court_data.get('position', 0),
                    start_date=court_data.get('start_date'),
                    end_date=court_data.get('end_date'),
                    url=court_data.get('url')
                )
                
                florida_courts[pattern] = court_info
                self.logger.info(f"Found court via pattern: {pattern} - {court_info.full_name}")
                
            except Exception as e:
                self.logger.debug(f"Pattern {pattern} not found: {e}")
                continue
        
        return florida_courts
    
    def _load_criminal_rules(self) -> List[CriminalRuleQuery]:
        """Load criminal procedure rules with search queries."""
        # Load from our existing parsed rules
        rules_file = Path("data/criminal_procedure_rules/parsed_rules.json")
        
        rules = []
        
        if rules_file.exists():
            with open(rules_file, 'r') as f:
                parsed_rules = json.load(f)
            
            for rule_data in parsed_rules:
                rule_number = rule_data.get('rule_number', '')
                rule_title = rule_data.get('rule_title', '')
                
                # Determine priority based on rule importance
                priority = self._determine_rule_priority(rule_number)
                expected_volume = self._estimate_rule_volume(rule_number)
                
                # Generate search variations
                search_variations = self._generate_search_variations(rule_number, rule_title)
                
                rule_query = CriminalRuleQuery(
                    rule_number=rule_number,
                    rule_title=rule_title,
                    priority=priority,
                    search_variations=search_variations,
                    expected_volume=expected_volume
                )
                
                rules.append(rule_query)
        
        else:
            # Fallback: create rules from known high-priority ones
            high_priority_rules = [
                ("3.850", "Motion to Vacate, Set Aside, or Correct Sentence"),
                ("3.851", "Collateral Relief After Death Sentence"),
                ("3.190", "Pretrial Motions"),
                ("3.220", "Discovery"),
                ("3.131", "Pretrial Release"),
                ("3.170", "Pleas"),
                ("3.800", "Sentencing"),
                ("3.600", "Speedy Trial")
            ]
            
            for rule_num, rule_title in high_priority_rules:
                rule_query = CriminalRuleQuery(
                    rule_number=rule_num,
                    rule_title=rule_title,
                    priority=1,
                    search_variations=self._generate_search_variations(rule_num, rule_title),
                    expected_volume="high"
                )
                rules.append(rule_query)
        
        self.logger.info(f"Loaded {len(rules)} criminal procedure rules")
        return rules
    
    def _determine_rule_priority(self, rule_number: str) -> int:
        """Determine priority level for a rule (1=high, 2=medium, 3=low)."""
        high_priority = {
            '3.850', '3.851', '3.852', '3.853',  # Post-conviction relief
            '3.190', '3.220',                     # Motions and discovery
            '3.131', '3.132',                     # Pretrial release/detention
            '3.170', '3.171',                     # Pleas
            '3.600',                              # Speedy trial
            '3.800', '3.801', '3.802'            # Sentencing
        }
        
        medium_priority = {
            '3.111', '3.112', '3.113',          # Attorney standards
            '3.140', '3.150', '3.160',          # Charging and arraignment
            '3.380', '3.390',                   # Trial procedures
            '3.700', '3.710', '3.720'           # Judgment procedures
        }
        
        if rule_number in high_priority:
            return 1
        elif rule_number in medium_priority:
            return 2
        else:
            return 3
    
    def _estimate_rule_volume(self, rule_number: str) -> str:
        """Estimate expected volume of decisions for a rule."""
        high_volume_rules = {'3.850', '3.851', '3.190', '3.220', '3.800'}
        medium_volume_rules = {'3.131', '3.170', '3.600', '3.111', '3.140'}
        
        if rule_number in high_volume_rules:
            return "high"
        elif rule_number in medium_volume_rules:
            return "medium"
        else:
            return "low"
    
    def _generate_search_variations(self, rule_number: str, rule_title: str) -> List[str]:
        """Generate search query variations for a rule."""
        # Use broader, non-quoted search terms that are more likely to match
        variations = [
            f"Rule {rule_number}",
            f"Criminal Procedure {rule_number}",
            f"Fla R Crim P {rule_number}",
        ]
        
        # Add title-based searches for common rules
        if 'motion to vacate' in rule_title.lower():
            variations.append('motion to vacate')
        elif 'discovery' in rule_title.lower():
            variations.append('criminal discovery')
        elif 'pretrial' in rule_title.lower():
            variations.append('pretrial release')
        elif 'post-conviction' in rule_title.lower() or 'postconviction' in rule_title.lower():
            variations.append('post-conviction')
        elif 'collateral relief' in rule_title.lower():
            variations.append('collateral relief')
            
        # Add a general "Rule 3." search for broader coverage
        if rule_number.startswith('3.'):
            variations.append(f'Rule 3')
        
        return variations
    
    def _load_progress(self) -> Dict:
        """Load harvest progress from file."""
        if self.progress_file.exists():
            try:
                with open(self.progress_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                self.logger.warning(f"Could not load progress: {e}")
        
        return {
            "completed_rules": [],
            "completed_queries": [],
            "total_documents": 0,
            "last_updated": None,
            "court_discovery_completed": False
        }
    
    def _save_progress(self):
        """Save harvest progress to file."""
        self.progress_data["last_updated"] = datetime.now(timezone.utc).isoformat()
        
        try:
            with open(self.progress_file, 'w') as f:
                json.dump(self.progress_data, f, indent=2)
        except Exception as e:
            self.logger.error(f"Could not save progress: {e}")
    
    def validate_florida_only(self, opinion_data: Dict) -> bool:
        """Validate that an opinion is from a Florida state court only."""
        court_id = opinion_data.get('cluster', {}).get('docket', {}).get('court', '')
        
        # Check if court is in our validated Florida courts list
        if court_id not in self.florida_courts:
            return False
        
        # Additional validation: check citation patterns
        citation = opinion_data.get('citation', {}).get('neutral_cite', '') or ''
        
        # Florida state court citations typically contain "So." for Southern Reporter
        if 'So.' not in citation and 'Fla.' not in citation:
            self.logger.debug(f"Suspicious citation pattern: {citation}")
            return False
        
        # Exclude federal citation patterns
        federal_patterns = ['F.2d', 'F.3d', 'F. Supp', 'F.Supp']
        if any(pattern in citation for pattern in federal_patterns):
            self.logger.debug(f"Federal citation detected: {citation}")
            return False
        
        return True
    
    def search_rule_opinions(self, rule: CriminalRuleQuery, max_results: int = 1000) -> List[OpinionResult]:
        """Search for opinions related to a specific criminal procedure rule."""
        self.logger.info(f"Searching for Rule {rule.rule_number}: {rule.rule_title}")
        
        all_opinions = []
        
        for i, query_text in enumerate(rule.search_variations):
            self.logger.info(f"  Query {i+1}/{len(rule.search_variations)}: {query_text}")
            
            # Build search parameters
            params = {
                'q': query_text,
                'type': 'o',  # Opinions
                'order_by': 'dateFiled desc',
                'page_size': 20
            }
            
            # Add court filtering for Florida courts only
            if self.florida_courts:
                court_ids = list(self.florida_courts.keys())
                params['court'] = ' OR '.join(f'court:{cid}' for cid in court_ids)
            
            try:
                # Search via search API
                search_data = self._make_request("search/", params)
                
                opinions_found = 0
                page_count = 0
                
                while search_data and opinions_found < max_results:
                    page_count += 1
                    results = search_data.get('results', [])
                    
                    self.logger.debug(f"    Page {page_count}: {len(results)} results")
                    
                    for result in results:
                        if opinions_found >= max_results:
                            break
                        
                        # Process each opinion result
                        opinion = self._process_search_result(result, rule.rule_number)
                        if opinion and self._is_valid_florida_opinion(opinion):
                            all_opinions.append(opinion)
                            opinions_found += 1
                    
                    # Get next page if available
                    next_url = search_data.get('next')
                    if next_url and opinions_found < max_results:
                        # Convert absolute URL to relative endpoint
                        next_endpoint = next_url.replace(self.api_base, '')
                        search_data = self._make_request(next_endpoint)
                    else:
                        break
                
                self.logger.info(f"    Found {opinions_found} valid opinions for query")
                
            except Exception as e:
                self.logger.error(f"Search failed for query '{query_text}': {e}")
                continue
        
        # Remove duplicates by opinion ID
        unique_opinions = {}
        for opinion in all_opinions:
            unique_opinions[opinion.id] = opinion
        
        final_opinions = list(unique_opinions.values())
        self.logger.info(f"Rule {rule.rule_number}: {len(final_opinions)} unique opinions found")
        
        return final_opinions
    
    def _process_search_result(self, result: Dict, rule_number: str) -> Optional[OpinionResult]:
        """Process a search result into an OpinionResult."""
        try:
            # Extract basic information
            opinion_id = result.get('id', '')
            court_id = result.get('court_id', '')  # Use court_id field
            court_name = result.get('court', '')   # court field contains court name
            case_name = result.get('caseName', '')
            date_filed = result.get('dateFiled', '')
            citation = result.get('citation', '')
            
            # Use court name from result, fallback to our mapping
            if not court_name and court_id in self.florida_courts:
                court_name = self.florida_courts[court_id].full_name
            
            # Extract text content
            text_content = result.get('text', '')
            
            # Find rule references in text
            rule_references = self._extract_rule_references(text_content)
            
            # Build CourtListener URL
            opinion_url = f"https://www.courtlistener.com/opinion/{opinion_id}/"
            
            opinion = OpinionResult(
                id=opinion_id,
                court_id=court_id,
                court_name=court_name,
                case_name=case_name,
                date_filed=date_filed,
                citation=citation,
                url=opinion_url,
                text=text_content,
                rule_references=rule_references,
                metadata={
                    'search_rule': rule_number,
                    'word_count': len(text_content.split()) if text_content else 0,
                    'extracted_at': datetime.now(timezone.utc).isoformat()
                }
            )
            
            return opinion
            
        except Exception as e:
            self.logger.error(f"Error processing search result: {e}")
            return None
    
    def _extract_rule_references(self, text: str) -> List[str]:
        """Extract criminal procedure rule references from text."""
        import re
        
        if not text:
            return []
        
        rule_patterns = [
            r'Rule\s+(\d+\.\d+)',
            r'Fla\.\s*R\.\s*Crim\.\s*P\.\s*(\d+\.\d+)',
            r'Florida\s+Rule\s+of\s+Criminal\s+Procedure\s+(\d+\.\d+)',
            r'Criminal\s+Rule\s+(\d+\.\d+)',
        ]
        
        references = set()
        
        for pattern in rule_patterns:
            matches = re.finditer(pattern, text, re.IGNORECASE)
            for match in matches:
                rule_ref = f"Rule {match.group(1)}"
                references.add(rule_ref)
        
        return sorted(list(references))
    
    def _is_valid_florida_opinion(self, opinion: OpinionResult) -> bool:
        """Validate that an opinion is from Florida state courts only."""
        # Check court is in our Florida courts list
        if opinion.court_id not in self.florida_courts:
            self.logger.debug(f"Opinion {opinion.id}: Invalid court {opinion.court_id}")
            return False
        
        # Check citation patterns
        if opinion.citation:
            # Should contain Florida patterns
            florida_patterns = ['So.', 'Fla.']
            has_florida_pattern = any(pattern in opinion.citation for pattern in florida_patterns)
            
            # Should not contain federal patterns
            federal_patterns = ['F.2d', 'F.3d', 'F. Supp', 'F.App', 'Fed.']
            has_federal_pattern = any(pattern in opinion.citation for pattern in federal_patterns)
            
            if has_federal_pattern:
                self.logger.debug(f"Opinion {opinion.id}: Federal citation {opinion.citation}")
                return False
            
            if not has_florida_pattern:
                self.logger.debug(f"Opinion {opinion.id}: No Florida citation pattern")
                # Still allow if no citation (some older cases)
        
        # Check for meaningful rule content (not just citation)
        if opinion.text:
            rule_mentions = len(opinion.rule_references)
            word_count = opinion.metadata.get('word_count', 0)
            
            # Require substantial content and rule discussion
            if word_count < 100 or rule_mentions == 0:
                self.logger.debug(f"Opinion {opinion.id}: Insufficient content or rule mentions")
                return False
        
        return True
    
    def _is_valid_florida_court_opinion(self, opinion: OpinionResult) -> bool:
        """Validate that an opinion is from Florida courts (less restrictive for complete dataset)."""
        # Check court is in our Florida courts list (primary validation)
        if opinion.court_id not in self.florida_courts:
            self.logger.debug(f"Opinion {opinion.id}: Invalid court {opinion.court_id}")
            return False
        
        # For complete dataset, we accept all Florida court opinions
        # Only exclude obviously invalid data
        if not opinion.case_name or not opinion.date_filed:
            self.logger.debug(f"Opinion {opinion.id}: Missing essential metadata")
            return False
            
        # Check for federal citation patterns (exclude federal cases)
        if opinion.citation:
            federal_patterns = ['F.2d', 'F.3d', 'F. Supp', 'F.App', 'Fed.']
            if any(pattern in opinion.citation for pattern in federal_patterns):
                self.logger.debug(f"Opinion {opinion.id}: Federal citation {opinion.citation}")
                return False
        
        return True
    
    def retrieve_all_court_opinions(self, court_id: str = "fla", start_date: str = None, end_date: str = None) -> List[OpinionResult]:
        """
        Retrieve ALL opinions from a specific court using systematic API crawl.
        
        Args:
            court_id: Court identifier (default "fla" for Florida Supreme Court)
            start_date: Start date in YYYY-MM-DD format (optional)
            end_date: End date in YYYY-MM-DD format (optional)
        
        Returns:
            List of all OpinionResult objects from the court
        """
        self.logger.info(f"Starting complete opinion retrieval for court: {court_id}")
        
        # Ensure Florida courts are discovered
        if not self.florida_courts:
            self.discover_florida_courts()
        
        all_opinions = []
        params = {
            'court': court_id,
            'type': 'o',  # opinions
            'order_by': 'dateFiled asc',  # chronological order
            'page_size': 50  # optimize for rate limits
        }
        
        # Add date filtering if specified
        if start_date:
            params['filed_after'] = start_date
        if end_date:
            params['filed_before'] = end_date
            
        try:
            # Initial request
            self.logger.info("Making initial request for complete court dataset...")
            response = self._make_request("search/", params)
            
            total_count = response.get('count', 0)
            self.logger.info(f"Found {total_count} total opinions in court {court_id}")
            
            page_count = 0
            processed_count = 0
            
            # Process all pages using cursor pagination
            while response:
                page_count += 1
                results = response.get('results', [])
                
                self.logger.info(f"Processing page {page_count}: {len(results)} results")
                
                for result in results:
                    opinion = self._process_search_result(result, "ALL_COURT_OPINIONS")
                    if opinion and self._is_valid_florida_court_opinion(opinion):
                        all_opinions.append(opinion)
                        processed_count += 1
                        
                        # Progress logging every 100 opinions
                        if processed_count % 100 == 0:
                            self.logger.info(f"Processed {processed_count} opinions...")
                
                # Get next page via cursor
                next_url = response.get('next')
                if next_url:
                    next_endpoint = next_url.replace(self.api_base, '')
                    self.logger.debug(f"Fetching next page: {next_endpoint}")
                    response = self._make_request(next_endpoint)
                else:
                    self.logger.info("No more pages available")
                    break
                    
        except Exception as e:
            self.logger.error(f"Error during complete opinion retrieval: {e}")
            raise
            
        self.logger.info(f"Complete retrieval finished: {len(all_opinions)} opinions from court {court_id}")
        return all_opinions
    
    def retrieve_opinions_by_date_range(self, court_id: str, start_year: int, end_year: int) -> Dict[int, List[OpinionResult]]:
        """
        Retrieve opinions for a court organized by year ranges.
        Useful for large datasets to manage memory and enable resumption.
        
        Args:
            court_id: Court identifier
            start_year: Starting year (inclusive)
            end_year: Ending year (inclusive)
            
        Returns:
            Dictionary mapping years to opinion lists
        """
        self.logger.info(f"Retrieving opinions for court {court_id} from {start_year} to {end_year}")
        
        opinions_by_year = {}
        
        for year in range(start_year, end_year + 1):
            self.logger.info(f"Processing year {year}...")
            
            start_date = f"{year}-01-01"
            end_date = f"{year}-12-31"
            
            try:
                year_opinions = self.retrieve_all_court_opinions(
                    court_id=court_id,
                    start_date=start_date,
                    end_date=end_date
                )
                opinions_by_year[year] = year_opinions
                self.logger.info(f"Year {year}: {len(year_opinions)} opinions retrieved")
                
                # Save year data immediately
                year_file = self.output_dir / f"complete_dataset" / f"opinions_{year}.jsonl"
                year_file.parent.mkdir(exist_ok=True, parents=True)
                
                with open(year_file, 'w') as f:
                    for opinion in year_opinions:
                        f.write(json.dumps(asdict(opinion)) + '\n')
                        
            except Exception as e:
                self.logger.error(f"Error processing year {year}: {e}")
                opinions_by_year[year] = []
                
        return opinions_by_year
    
    def validate_completeness_against_sample(self, sample_cases: List[Dict]) -> Dict[str, Any]:
        """
        Validate completeness by cross-referencing with known sample cases.
        
        Args:
            sample_cases: List of known cases to verify (with case_name, date, etc.)
            
        Returns:
            Validation report with found/missing cases
        """
        self.logger.info("Validating completeness against sample cases...")
        
        # Get all our retrieved opinions
        all_files = list(self.output_dir.glob("complete_dataset/*.jsonl"))
        our_cases = []
        
        for file_path in all_files:
            with open(file_path, 'r') as f:
                for line in f:
                    case_data = json.loads(line)
                    our_cases.append(case_data)
        
        validation_results = {
            "sample_size": len(sample_cases),
            "found_cases": [],
            "missing_cases": [],
            "coverage_percentage": 0.0,
            "validation_date": datetime.now(timezone.utc).isoformat()
        }
        
        for sample_case in sample_cases:
            found = False
            sample_name = sample_case.get('case_name', '').lower()
            sample_date = sample_case.get('date_filed', '')
            
            for our_case in our_cases:
                our_name = our_case.get('case_name', '').lower()
                our_date = our_case.get('date_filed', '')
                
                # Fuzzy matching for case names and exact date matching
                if sample_name in our_name or our_name in sample_name:
                    if sample_date == our_date:
                        found = True
                        validation_results["found_cases"].append({
                            "sample_case": sample_case,
                            "matched_case": our_case
                        })
                        break
            
            if not found:
                validation_results["missing_cases"].append(sample_case)
        
        # Calculate coverage
        found_count = len(validation_results["found_cases"])
        validation_results["coverage_percentage"] = (found_count / len(sample_cases)) * 100
        
        self.logger.info(f"Validation complete: {found_count}/{len(sample_cases)} cases found ({validation_results['coverage_percentage']:.1f}%)")
        
        # Save validation results
        validation_file = self.output_dir / "validation" / "completeness_report.json"
        validation_file.parent.mkdir(exist_ok=True, parents=True)
        
        with open(validation_file, 'w') as f:
            json.dump(validation_results, f, indent=2)
            
        return validation_results
    
    def generate_coverage_report(self) -> Dict[str, Any]:
        """
        Generate comprehensive coverage report for retrieved data.
        
        Returns:
            Detailed coverage statistics and analysis
        """
        self.logger.info("Generating coverage report...")
        
        # Collect all opinion data
        all_files = list(self.output_dir.glob("**/*.jsonl"))
        total_opinions = 0
        date_coverage = {}
        case_types = {}
        yearly_counts = {}
        
        for file_path in all_files:
            with open(file_path, 'r') as f:
                for line in f:
                    try:
                        opinion = json.loads(line)
                        total_opinions += 1
                        
                        # Date analysis
                        date_filed = opinion.get('date_filed', '')
                        if date_filed:
                            year = date_filed[:4]
                            yearly_counts[year] = yearly_counts.get(year, 0) + 1
                        
                        # Case type analysis (basic)
                        case_name = opinion.get('case_name', '').lower()
                        if 'v.' in case_name:
                            case_types['civil_criminal'] = case_types.get('civil_criminal', 0) + 1
                        elif 'in re' in case_name:
                            case_types['in_re'] = case_types.get('in_re', 0) + 1
                        else:
                            case_types['other'] = case_types.get('other', 0) + 1
                            
                    except json.JSONDecodeError:
                        continue
        
        # Calculate coverage statistics
        earliest_year = min(yearly_counts.keys()) if yearly_counts else "Unknown"
        latest_year = max(yearly_counts.keys()) if yearly_counts else "Unknown"
        avg_per_year = total_opinions / len(yearly_counts) if yearly_counts else 0
        
        coverage_report = {
            "total_opinions": total_opinions,
            "date_range": {
                "earliest_year": earliest_year,
                "latest_year": latest_year,
                "years_covered": len(yearly_counts),
                "average_per_year": round(avg_per_year, 1)
            },
            "yearly_distribution": yearly_counts,
            "case_type_distribution": case_types,
            "files_processed": len(all_files),
            "report_generated": datetime.now(timezone.utc).isoformat()
        }
        
        # Save coverage report
        report_file = self.output_dir / "metadata" / "coverage_report.json"
        report_file.parent.mkdir(exist_ok=True, parents=True)
        
        with open(report_file, 'w') as f:
            json.dump(coverage_report, f, indent=2)
            
        self.logger.info(f"Coverage report generated: {total_opinions} total opinions, {earliest_year}-{latest_year}")
        return coverage_report
    
    def harvest_high_priority_rules(self) -> int:
        """Harvest opinions for high-priority criminal procedure rules."""
        self.logger.info("Starting harvest of high-priority criminal procedure rules")
        
        high_priority_rules = [rule for rule in self.criminal_rules if rule.priority == 1]
        total_documents = 0
        
        for rule in high_priority_rules:
            if rule.rule_number in self.progress_data.get('completed_rules', []):
                self.logger.info(f"Skipping already completed rule {rule.rule_number}")
                continue
            
            try:
                opinions = self.search_rule_opinions(rule, max_results=500)
                
                if opinions:
                    # Save opinions to file
                    rule_file = self.output_dir / f"rule_{rule.rule_number.replace('.', '_')}_opinions.jsonl"
                    
                    with open(rule_file, 'w') as f:
                        for opinion in opinions:
                            f.write(json.dumps(asdict(opinion)) + '\n')
                    
                    self.logger.info(f"Saved {len(opinions)} opinions for Rule {rule.rule_number}")
                    total_documents += len(opinions)
                    
                    # Update progress
                    self.progress_data['completed_rules'].append(rule.rule_number)
                    self.progress_data['total_documents'] += len(opinions)
                    self._save_progress()
                
                # Respect rate limits with longer pause between rules
                self.logger.info("Pausing 10 seconds between rules...")
                time.sleep(10)
                
            except Exception as e:
                self.logger.error(f"Failed to harvest Rule {rule.rule_number}: {e}")
                continue
        
        self.logger.info(f"High-priority harvest complete: {total_documents} total documents")
        return total_documents
    
    def generate_harvest_report(self) -> Dict:
        """Generate a comprehensive harvest report."""
        report = {
            "harvest_summary": {
                "total_rules_processed": len(self.progress_data.get('completed_rules', [])),
                "total_documents_harvested": self.progress_data.get('total_documents', 0),
                "florida_courts_discovered": len(self.florida_courts),
                "last_updated": self.progress_data.get('last_updated'),
            },
            "florida_courts": {
                court_id: {
                    "name": court.full_name,
                    "active": court.end_date is None
                }
                for court_id, court in self.florida_courts.items()
            },
            "rules_completed": self.progress_data.get('completed_rules', []),
            "processing_stats": {
                "requests_made": "tracked_in_logs",
                "rate_limit_compliance": "0.8s between requests",
                "data_validation": "florida_state_courts_only"
            }
        }
        
        # Save report
        report_file = self.output_dir / "harvest_report.json"
        with open(report_file, 'w') as f:
            json.dump(report, f, indent=2)
        
        self.logger.info(f"Generated harvest report: {report_file}")
        return report


def main():
    """Main function to test the harvester setup."""
    print("🏛️ CourtListener Harvester for Florida Criminal Procedure Rules")
    print("=" * 70)
    
    try:
        harvester = CourtListenerHarvester()
        
        # Test court discovery
        print("\n1. Testing court discovery...")
        courts = harvester.discover_florida_courts()
        
        if courts:
            print(f"✅ Successfully discovered {len(courts)} Florida courts")
            for court_id, court in courts.items():
                print(f"   - {court_id}: {court.full_name}")
        else:
            print("❌ No Florida courts discovered")
            return False
        
        print("\n2. Criminal rules loaded:")
        high_priority = [r for r in harvester.criminal_rules if r.priority == 1]
        print(f"   - High priority: {len(high_priority)} rules")
        print(f"   - Total rules: {len(harvester.criminal_rules)} rules")
        
        print("\n✅ Harvester setup successful!")
        print("Ready to begin systematic harvest of Florida court decisions.")
        
        return True
        
    except Exception as e:
        print(f"❌ Setup failed: {e}")
        return False


if __name__ == "__main__":
    success = main()
    exit(0 if success else 1)