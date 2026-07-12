from src.services.openalex.client import openalex_get_json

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
    data = await openalex_get_json(
        "/works",
        params={
            "filter": f"cites:{id},type:{pub_filter}",
            "per_page": 1,
            "select": "id,doi,type",
        },
        include_xpac=True,
    )
    return bool(data.get("results"))
