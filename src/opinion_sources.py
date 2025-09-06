#!/usr/bin/env python3
"""
Florida appellate court opinion sources and topic queries.
"""

# Florida Rules of Criminal Procedure PDF (July 2025 version)
FSC_RULES_PDF = "https://www-media.floridabar.org/uploads/2025/07/2025.07.10-Criminal-Procedure-Rules.pdf"

# Unified FSC + all appellate courts (supports query)
FSC_UNIFIED_SEARCH = "https://supremecourt.flcourts.gov/Opinions/Opinion-Search-For-All-Appellate-Courts"

# Courts list: (code, base_url, supports_query)
# 3DCA/4DCA/FSC support query=; archives (1/2/5/6) are pagination-only.
DCA_LIST = [
    ("1DCA", "https://1dca.flcourts.gov/Opinions/Opinions-Archive", False),
    ("2DCA", "https://2dca.flcourts.gov/Opinions/Opinions-Archive", False),
    ("3DCA", "https://3dca.flcourts.gov/Opinions/Search-Opinions", True),
    ("4DCA", "https://4dca.flcourts.gov/search", True),
    ("5DCA", "https://5dca.flcourts.gov/Opinions/Opinions-Archive", False),
    ("6DCA", "https://6dca.flcourts.gov/Opinions/Opinions-Archive", False),
]

# Topic queries for doctrine-focused seeded crawling
TOPIC_QUERIES = [
    # Criminal procedure topics
    "3.191 speedy trial recapture waiver",
    "775.15 diligent search commencement prosecution",
    "901.151 stop and frisk",
    "Melton functional arrest",
    
    # Evidence and standards
    "preponderance clear and convincing",
    "abuse of discretion standard of review",
    "de novo review legal questions",
    
    # Constitutional issues
    "fourth amendment reasonable suspicion",
    "miranda custody interrogation",
    "ineffective assistance counsel Strickland",
    
    # Procedural rules
    "3.850 postconviction relief",
    "3.800 correction sentence",
    "rule 9.140 appellate procedure criminal",
    
    # Recent doctrinal developments
    "COVID tolling emergency order",
    "virtual hearing due process",
    "sovereign immunity waiver",
    
    # Civil procedure crossovers
    "1.540 relief from judgment",
    "certiorari jurisdiction",
    "prohibition mandamus extraordinary writ",
]

# Allowed public government hosts (whitelist for safety)
ALLOWED_HOSTS = [
    "flcourts.gov",
    "supremecourt.flcourts.gov",
    "1dca.flcourts.gov",
    "2dca.flcourts.gov",
    "3dca.flcourts.gov",
    "4dca.flcourts.gov",
    "5dca.flcourts.gov",
    "6dca.flcourts.gov",
    "floridabar.org",
    "www-media.floridabar.org",
]

# Opinion types to prioritize
OPINION_TYPES = [
    "written opinion",
    "per curiam affirmed",
    "per curiam reversed",
    "en banc",
    "certified question",
    "certified conflict",
]

# Search result limits
DEFAULT_LIMIT = 50
DEFAULT_PAGES = 4
DEFAULT_RPS = 1.0  # Default requests per second (polite)