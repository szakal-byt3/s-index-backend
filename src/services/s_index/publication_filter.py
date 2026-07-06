from src.core.http import get_http_client

OPENALEX_BASE_URL = "https://api.openalex.org"
PUBLICATION_TYPES = [
    "article",
    "book-chapter",
    "dissertation",
    "preprint",
    "book",
    "review",
    "letter",
    "report",
]


def is_publication(work_type: str | None) -> bool:
    return work_type in PUBLICATION_TYPES


async def has_direct_publication(id: str) -> bool:
    pub_filter = "|".join(PUBLICATION_TYPES)
    url = (
        f"{OPENALEX_BASE_URL}/works?include_xpac=true&filter=cites:{id},"
        f"type:{pub_filter}&per-page=1&select=id,doi,type"
    )
    client = get_http_client()
    res = await client.get(url)
    res.raise_for_status()
    return bool(res.json().get("results"))
