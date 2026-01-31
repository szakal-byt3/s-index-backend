"""
Test script to verify data journal publication counts for test authors.
"""
import os
import sys
import pytest
import httpx

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from enums import DataJournal
import main

JOURNAL_NAMES = {
    DataJournal.SCIENTIFIC_DATA_PUBS: "Scientific Data",
    DataJournal.ESSD_PUBS: "ESSD",
    DataJournal.GIGASCIENCE_PUBS: "GigaScience",
    DataJournal.BDS_PUBS: "Biodiversity Data Journal",
}

# Test authors with verified ORCIDs and OpenAlex IDs
# Counts verified manually and filtered to articles only (excludes errata, editorials, preprints, reviews)
TEST_AUTHORS = [
    # ESSD authors
    {"name": "Pierre Friedlingstein", "orcid": "0000-0003-3309-4739", "openalex_id": "A5006387896", 
     "expected_counts": {DataJournal.ESSD_PUBS: 19, DataJournal.SCIENTIFIC_DATA_PUBS: 1, DataJournal.GIGASCIENCE_PUBS: 0, DataJournal.BDS_PUBS: 0}},
    {"name": "Philippe Ciais", "orcid": "0000-0001-8560-4943", "openalex_id": "A5070378593", 
     "expected_counts": {DataJournal.ESSD_PUBS: 43, DataJournal.SCIENTIFIC_DATA_PUBS: 19, DataJournal.GIGASCIENCE_PUBS: 0, DataJournal.BDS_PUBS: 0}},
    # Scientific Data authors  
    {"name": "Susanna-Assunta Sansone", "orcid": "0000-0001-5306-5690", "openalex_id": "A5008806860", 
     "expected_counts": {DataJournal.ESSD_PUBS: 0, DataJournal.SCIENTIFIC_DATA_PUBS: 12, DataJournal.GIGASCIENCE_PUBS: 5, DataJournal.BDS_PUBS: 0}},  # excludes 2 errata, 1 editorial
    {"name": "Libby Hemphill", "orcid": "0000-0002-3793-7281", "openalex_id": "A5077179813", 
     "expected_counts": {DataJournal.ESSD_PUBS: 0, DataJournal.SCIENTIFIC_DATA_PUBS: 2, DataJournal.GIGASCIENCE_PUBS: 0, DataJournal.BDS_PUBS: 0}},
    # GigaScience authors
    {"name": "Huanming Yang", "orcid": "0000-0002-0858-3410", "openalex_id": "A5004969934", 
     "expected_counts": {DataJournal.ESSD_PUBS: 0, DataJournal.SCIENTIFIC_DATA_PUBS: 4, DataJournal.GIGASCIENCE_PUBS: 42, DataJournal.BDS_PUBS: 0}},
    {"name": "Björn Grüning", "orcid": "0000-0002-3079-6586", "openalex_id": "A5006559585", 
     "expected_counts": {DataJournal.ESSD_PUBS: 0, DataJournal.SCIENTIFIC_DATA_PUBS: 1, DataJournal.GIGASCIENCE_PUBS: 16, DataJournal.BDS_PUBS: 0}},
    # Biodiversity Data Journal authors
    {"name": "Lyubomir Penev", "orcid": "0000-0002-2186-5033", "openalex_id": "A5036757765", 
     "expected_counts": {DataJournal.ESSD_PUBS: 0, DataJournal.SCIENTIFIC_DATA_PUBS: 0, DataJournal.GIGASCIENCE_PUBS: 2, DataJournal.BDS_PUBS: 11}},
    {"name": "Pavel Stoev", "orcid": "0000-0002-5702-5677", "openalex_id": "A5030314279", 
     "expected_counts": {DataJournal.ESSD_PUBS: 0, DataJournal.SCIENTIFIC_DATA_PUBS: 0, DataJournal.GIGASCIENCE_PUBS: 1, DataJournal.BDS_PUBS: 6}},
    # Negative test case - author with NO data journal publications
    {"name": "Scott Chamberlain", "orcid": "0000-0003-1444-9135", "openalex_id": "A5051081715", 
     "expected_counts": {DataJournal.ESSD_PUBS: 0, DataJournal.SCIENTIFIC_DATA_PUBS: 0, DataJournal.GIGASCIENCE_PUBS: 0, DataJournal.BDS_PUBS: 0}},
]


@pytest.fixture
async def http_client():
    """Create an HTTP client and attach it to app.state for the backend functions to use."""
    async with httpx.AsyncClient(timeout=30.0) as client:
        # Inject the client into app.state so get_author_work_stats can use it
        main.app.state.http = client
        yield client


@pytest.mark.parametrize("author", TEST_AUTHORS, ids=[a["name"] for a in TEST_AUTHORS])
async def test_author_journal_counts(http_client, author):
    """
    Test that get_author_work_stats returns correct data journal counts.
    
    This tests the actual backend function used in production, not a duplicate implementation.
    """
    # Call the actual backend function
    domain_counts, journal_counts = await main.get_author_work_stats(author["openalex_id"])
    
    # Verify each journal count matches expected
    for journal, expected_count in author["expected_counts"].items():
        actual_count = journal_counts.get(journal, 0)
        assert actual_count == expected_count, (
            f"{author['name']}: {JOURNAL_NAMES[journal]} count mismatch - "
            f"expected {expected_count}, got {actual_count}"
        )


async def test_domain_counts_structure(http_client):
    """Test that get_author_work_stats returns properly structured domain counts."""
    # Use a known author with publications
    domain_counts, journal_counts = await main.get_author_work_stats("A5006387896")  # Pierre Friedlingstein
    
    # Verify domain_counts has all expected keys
    expected_domains = ["Life Sciences", "Social Sciences", "Physical Sciences", "Health Sciences", "no_domain"]
    for domain in expected_domains:
        assert domain in domain_counts, f"Missing domain key: {domain}"
        assert isinstance(domain_counts[domain], int), f"Domain count should be int: {domain}"
    
    # Verify journal_counts has all DataJournal enum keys
    for journal in DataJournal:
        assert journal in journal_counts, f"Missing journal key: {journal}"
        assert isinstance(journal_counts[journal], int), f"Journal count should be int: {journal}"


async def test_negative_case_zero_counts(http_client):
    """Test that an author with no data journal publications returns all zeros."""
    # Scott Chamberlain has 0 publications in all 4 data journals
    domain_counts, journal_counts = await main.get_author_work_stats("A5051081715")
    
    for journal in DataJournal:
        assert journal_counts[journal] == 0, (
            f"Expected 0 for {JOURNAL_NAMES[journal]}, got {journal_counts[journal]}"
        )


# Allow running as a script for manual testing
if __name__ == "__main__":
    import asyncio
    
    async def run_manual_tests():
        print("=" * 60)
        print("S-INDEX DATA JOURNAL VERIFICATION TEST")
        print("Testing actual backend code: main.get_author_work_stats()")
        print("=" * 60)
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            main.app.state.http = client
            
            passed = 0
            failed = 0
            
            for author in TEST_AUTHORS:
                print(f"\n{'='*60}")
                print(f"Testing: {author['name']}")
                print(f"OpenAlex ID: {author['openalex_id']}")
                print("-" * 60)
                
                try:
                    domain_counts, journal_counts = await main.get_author_work_stats(author["openalex_id"])
                    
                    all_match = True
                    print("\nJournal Publication Counts (articles only):")
                    for journal in DataJournal:
                        expected = author["expected_counts"].get(journal, 0)
                        actual = journal_counts.get(journal, 0)
                        marker = "✓" if actual == expected else "✗"
                        print(f"  {JOURNAL_NAMES[journal]}: {actual} {marker}")
                        if actual != expected:
                            all_match = False
                            print(f"    ^ Expected {expected}")
                    
                    if all_match:
                        passed += 1
                        print("\n  PASSED")
                    else:
                        failed += 1
                        print("\n  FAILED")
                        
                except Exception as e:
                    failed += 1
                    print(f"\n  ERROR: {e}")
            
            print(f"\n{'='*60}")
            print(f"RESULTS: {passed} passed, {failed} failed")
            print("=" * 60)
    
    asyncio.run(run_manual_tests())
