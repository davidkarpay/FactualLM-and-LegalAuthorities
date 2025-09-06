#!/usr/bin/env python3
"""
Debug version of jury instructions crawler to examine content structure.
"""
import httpx
from bs4 import BeautifulSoup
from urllib.parse import urljoin

def debug_main_page():
    """Debug what's on the main instructions page."""
    url = "https://www.floridabar.org/rules/florida-standard-jury-instructions/criminal-jury-instructions-home/criminal-jury-instructions/"
    headers = {
        "User-Agent": "FL-LegalAuthorities/1.0 (+criminal-jury-instructions)"
    }
    
    print(f"Fetching: {url}")
    
    try:
        with httpx.Client(timeout=30, headers=headers, follow_redirects=True) as client:
            response = client.get(url)
            response.raise_for_status()
            html = response.text
            
        print(f"Response status: {response.status_code}")
        print(f"Content length: {len(html)} characters")
        
        soup = BeautifulSoup(html, 'html.parser')
        
        # Look for links
        links = soup.find_all('a', href=True)
        print(f"\nFound {len(links)} links:")
        
        relevant_links = []
        for link in links:
            href = link.get('href', '')
            text = link.get_text(strip=True)
            
            # Look for instruction-related links
            if any(keyword in text.lower() for keyword in 
                   ['instruction', 'criminal', 'jury', 'chapter', 'pdf', 'document']):
                full_url = urljoin("https://www.floridabar.org", href)
                relevant_links.append((text, full_url))
                print(f"  - {text[:60]}... → {full_url}")
        
        # Look for specific content patterns
        text_content = soup.get_text()
        
        # Look for instruction numbers
        import re
        instruction_patterns = re.findall(r'\b\d+\.\d+(?:\.\d+)?\b', text_content)
        if instruction_patterns:
            print(f"\nFound instruction number patterns: {instruction_patterns[:10]}...")
        
        # Look for chapter references
        chapter_patterns = re.findall(r'Chapter\s+\d+', text_content, re.IGNORECASE)
        if chapter_patterns:
            print(f"Found chapter references: {chapter_patterns[:5]}...")
        
        # Look for specific jury instruction content
        jury_keywords = ['defendant is charged', 'state must prove', 'elements', 'burden of proof']
        for keyword in jury_keywords:
            if keyword in text_content.lower():
                print(f"Found jury instruction keyword: '{keyword}'")
        
        # Save sample of content for analysis
        with open("debug_jury_content.html", "w", encoding="utf-8") as f:
            f.write(html)
        print(f"\nSaved full content to debug_jury_content.html")
        
        return relevant_links
        
    except Exception as e:
        print(f"Error: {e}")
        return []

def debug_specific_url(url: str, name: str):
    """Debug content of a specific URL."""
    headers = {
        "User-Agent": "FL-LegalAuthorities/1.0 (+criminal-jury-instructions)"
    }
    
    print(f"\n{'='*60}")
    print(f"Debugging: {name}")
    print(f"URL: {url}")
    
    try:
        with httpx.Client(timeout=30, headers=headers, follow_redirects=True) as client:
            response = client.get(url)
            response.raise_for_status()
            content = response.content
            
        print(f"Content-Type: {response.headers.get('Content-Type', 'unknown')}")
        print(f"Content length: {len(content)} bytes")
        
        # Check if it's a PDF
        if content.startswith(b'%PDF'):
            print("Content is a PDF file")
            # Save PDF for analysis
            filename = f"debug_{name.replace(' ', '_')}.pdf"
            with open(filename, "wb") as f:
                f.write(content)
            print(f"Saved PDF to {filename}")
        else:
            # Try to parse as HTML
            html = content.decode('utf-8', errors='ignore')
            soup = BeautifulSoup(html, 'html.parser')
            
            text_content = soup.get_text()
            print(f"Text content length: {len(text_content)} characters")
            
            # Look for instruction patterns
            import re
            instruction_nums = re.findall(r'\b\d+\.\d+(?:\.\d+)?\s+[A-Z][^.]*', text_content)
            if instruction_nums:
                print(f"Found {len(instruction_nums)} potential instructions:")
                for inst in instruction_nums[:5]:
                    print(f"  - {inst[:80]}...")
            
            # Save HTML sample
            filename = f"debug_{name.replace(' ', '_')}.html"
            with open(filename, "w", encoding="utf-8") as f:
                f.write(html)
            print(f"Saved HTML to {filename}")
            
    except Exception as e:
        print(f"Error processing {url}: {e}")

if __name__ == "__main__":
    print("Debugging Florida Criminal Jury Instructions...")
    
    # Debug main page
    relevant_links = debug_main_page()
    
    # Debug each relevant link
    for text, url in relevant_links[:3]:  # Only check first 3 to avoid overwhelming
        debug_specific_url(url, text)