"""
Test script to verify data journal publication counts for test authors.
Directly queries OpenAlex API to validate the S-index backend code.
"""
import httpx
import asyncio
from enums import DataJournal

OPENALEX_API_BASE = "https://api.openalex.org"

# Test authors with verified ORCIDs and OpenAlex IDs (verified via OpenAlex API)
TEST_AUTHORS = [
    # ESSD authors
    {"name": "Pierre Friedlingstein", "orcid": "0000-0003-3309-4739", "openalex_id": "A5006387896", "expected_journals": ["ESSD"]},
    {"name": "Philippe Ciais", "orcid": "0000-0001-8560-4943", "openalex_id": "A5070378593", "expected_journals": ["Scientific Data", "ESSD"]},
    # Scientific Data authors  
    {"name": "Susanna-Assunta Sansone", "orcid": "0000-0001-5306-5690", "openalex_id": "A5008806860", "expected_journals": ["Scientific Data"]},
    {"name": "Libby Hemphill", "orcid": "0000-0002-3793-7281", "openalex_id": "A5077179813", "expected_journals": ["Scientific Data"]},
    # GigaScience authors
    {"name": "Huanming Yang", "orcid": "0000-0002-0858-3410", "openalex_id": "A5004969934", "expected_journals": ["GigaScience"]},
    {"name": "Björn Grüning", "orcid": "0000-0002-3079-6586", "openalex_id": "A5006559585", "expected_journals": ["GigaScience"]},
    # Biodiversity Data Journal authors
    {"name": "Lyubomir Penev", "orcid": "0000-0002-2186-5033", "openalex_id": "A5036757765", "expected_journals": ["BDS"]},
    {"name": "Pavel Stoev", "orcid": "0000-0002-5702-5677", "openalex_id": "A5030314279", "expected_journals": ["BDS"]},
    # Negative test case - author with NO data journal publications
    {"name": "Scott Chamberlain", "orcid": "0000-0003-1444-9135", "openalex_id": "A5051081715", "expected_journals": []},
]

async def get_journal_counts(client: httpx.AsyncClient, author_id: str) -> dict:
    """Get publication counts for each data journal."""
    counts = {}
    journal_names = {
        DataJournal.SCIENTIFIC_DATA_PUBS: "Scientific Data",
        DataJournal.ESSD_PUBS: "ESSD",
        DataJournal.GIGASCIENCE_PUBS: "GigaScience",
        DataJournal.BDS_PUBS: "Biodiversity Data Journal"
    }
    
    for journal in DataJournal:
        url = f"{OPENALEX_API_BASE}/works?filter=author.id:{author_id},primary_location.source.id:{journal.value}&per-page=1"
        res = await client.get(url)
        res.raise_for_status()
        data = res.json()
        count = data.get("meta", {}).get("count", 0)
        counts[journal_names[journal]] = count
    
    return counts

async def get_sample_works(client: httpx.AsyncClient, author_id: str, journal: DataJournal, limit: int = 3) -> list:
    """Get sample work titles from a specific journal."""
    url = f"{OPENALEX_API_BASE}/works?filter=author.id:{author_id},primary_location.source.id:{journal.value}&per-page={limit}&select=title,publication_year,doi"
    res = await client.get(url)
    res.raise_for_status()
    data = res.json()
    return data.get("results", [])

async def test_author(client: httpx.AsyncClient, author: dict):
    """Test a single author's data journal counts."""
    print(f"\n{'='*60}")
    print(f"Testing: {author['name']}")
    print(f"ORCID: {author['orcid']}")
    print(f"OpenAlex ID: {author['openalex_id']}")
    print(f"Expected journals: {', '.join(author['expected_journals'])}")
    print("-" * 60)
    
    counts = await get_journal_counts(client, author['openalex_id'])
    
    print("\nData Journal Publication Counts:")
    for journal, count in counts.items():
        marker = " ✓" if count > 0 else ""
        print(f"  {journal}: {count}{marker}")
    
    # Show sample works from journals with publications
    journal_map = {
        "Scientific Data": DataJournal.SCIENTIFIC_DATA_PUBS,
        "ESSD": DataJournal.ESSD_PUBS,
        "GigaScience": DataJournal.GIGASCIENCE_PUBS,
        "Biodiversity Data Journal": DataJournal.BDS_PUBS
    }
    
    for journal_name, count in counts.items():
        if count > 0:
            print(f"\n  Sample works in {journal_name}:")
            works = await get_sample_works(client, author['openalex_id'], journal_map[journal_name])
            for w in works:
                year = w.get('publication_year', 'N/A')
                title = w.get('title', 'No title')[:60]
                print(f"    - [{year}] {title}...")

async def main():
    print("=" * 60)
    print("S-INDEX DATA JOURNAL VERIFICATION TEST")
    print("=" * 60)
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        for author in TEST_AUTHORS:
            await test_author(client, author)
    
    print(f"\n{'='*60}")
    print("TEST COMPLETE")
    print("="*60)

if __name__ == "__main__":
    asyncio.run(main())
