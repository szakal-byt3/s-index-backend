from src.core.http import get_http_client

DATACITE_BASE_URL = "https://api.test.datacite.org"


async def get_datacite_orcids() -> dict:
    url = f"{DATACITE_BASE_URL}/dois?random=true&page[size]=1000"
    client = get_http_client()
    res = await client.get(url)
    res.raise_for_status()
    return res.json()
