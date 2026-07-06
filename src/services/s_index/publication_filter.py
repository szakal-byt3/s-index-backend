

def is_publication(work_type: str) -> bool:
    PUB_TYPES = ["article", "book-chapter", "dissertation", "preprint", "book", "review", "letter", "report"]
    if work_type in PUB_TYPES:
        return True
    return False


async def has_direct_publication(id: str) -> bool:
    PUB_TYPES = ["article", "book-chapter", "dissertation", "preprint", "book", "review", "letter", "report"]
    PUB_FILTER = "|".join(PUB_TYPES)
    url = (
        f"https://api.openalex.org/works?include_xpac=true&filter=cites:{id},"
        f"type:{PUB_FILTER}&per-page=1&select=id,doi,type"
    )
    client = app.state.http
    res = await client.get(url)
    data = res.json()
    if data["results"]:
        return True