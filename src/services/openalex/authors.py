from src.services.openalex.client import (
    OpenAlexNotFoundError,
    OpenAlexUpstreamError,
    openalex_get_json,
)
from src.utils.ids import remove_id_url_prefix

# Keep this list intentionally conservative. OpenAlex rejects the whole request
# when any selected field is invalid, so avoid convenience/name fields unless the
# Authors API explicitly supports them. In July 2026 OpenAlex supports `full_name`
# but not the older `longest_name` / `parsed_longest_name` fields.
AUTHOR_SELECT = ",".join(
    [
        "id",
        "orcid",
        "display_name",
        "display_name_alternatives",
        "full_name",
        "works_count",
        "cited_by_count",
        "summary_stats",
        "last_known_institutions",
        "topics",
    ]
)


def normalize_openalex_author_id(value: str) -> str:
    value = value.strip().rstrip("/")
    if value.startswith("https://openalex.org/"):
        value = value.rsplit("/", 1)[-1]
    return value.upper()


def normalize_orcid(value: str) -> str:
    value = value.strip().rstrip("/")
    if value.startswith("https://orcid.org/"):
        value = value.rsplit("/", 1)[-1]
    return value.upper()


def _nested_display_name(value: dict | None) -> str | None:
    return value.get("display_name") if isinstance(value, dict) else None


def _institution_response(institution: dict | None) -> dict | None:
    if not institution:
        return None
    return {
        "id": remove_id_url_prefix(institution.get("id")),
        "display_name": institution.get("display_name"),
        "ror": institution.get("ror"),
        "country_code": institution.get("country_code"),
        "type": institution.get("type"),
    }


def _author_response(author: dict) -> dict:
    last_known_institutions = [
        _institution_response(institution)
        for institution in author.get("last_known_institutions") or []
        if institution
    ]
    topics = author.get("topics", []) or []
    top_topic = topics[0] if topics else None
    domain = _nested_display_name(top_topic.get("domain") if isinstance(top_topic, dict) else None)
    field = _nested_display_name(top_topic.get("field") if isinstance(top_topic, dict) else None)

    return {
        "openalex_id": remove_id_url_prefix(author.get("id")),
        "orcid": remove_id_url_prefix(author.get("orcid")),
        "display_name": author.get("display_name") or author.get("full_name"),
        # Kept as a response alias so the frontend remains backward-compatible
        # with older mockup/service code that expected `longest_name`.
        "longest_name": author.get("full_name") or author.get("display_name"),
        "full_name": author.get("full_name"),
        "display_name_alternatives": author.get("display_name_alternatives") or [],
        "works_count": author.get("works_count"),
        "cited_by_count": author.get("cited_by_count"),
        "summary_stats": author.get("summary_stats") or {},
        "h_index": (author.get("summary_stats") or {}).get("h_index"),
        "i10_index": (author.get("summary_stats") or {}).get("i10_index"),
        "last_known_institutions": last_known_institutions,
        "institution": (last_known_institutions[0] if last_known_institutions else None),
        "domain": domain,
        "field": field,
        "topics": topics[:5],
    }


async def check_for_openalex_id(orcid: str) -> str | None:
    try:
        normalized_orcid = normalize_orcid(orcid)
        data = await openalex_get_json(
            f"/authors/https://orcid.org/{normalized_orcid}",
            params={"select": "id,orcid"},
        )
    except OpenAlexNotFoundError:
        return None

    return remove_id_url_prefix(data.get("id"))


async def search_authors_by_name(query: str, per_page: int = 10) -> dict:
    data = await openalex_get_json(
        "/authors",
        params={
            "search": query,
            "per_page": min(max(per_page, 1), 25),
            "select": AUTHOR_SELECT,
        },
    )
    results = [_author_response(author) for author in data.get("results", [])]
    return {
        "query": query,
        "count": data.get("meta", {}).get("count", len(results)),
        "results": results,
    }


async def get_author_num_datasets_openalex(
    id: str,
    include_xpac: bool = False,
    use_orcid: bool = False,
) -> int:
    normalized_id = normalize_orcid(id) if use_orcid else normalize_openalex_author_id(id)
    id_filter = "authorships.author.orcid" if use_orcid else "authorships.author.id"
    data = await openalex_get_json(
        "/works",
        params={
            "filter": f"{id_filter}:{normalized_id},type:dataset",
            "per_page": 1,
            "select": "id",
        },
        include_xpac=include_xpac,
    )
    count = (data.get("meta") or {}).get("count")
    if count is None:
        raise OpenAlexUpstreamError(
            "OpenAlex response is missing meta.count",
            endpoint="/works",
        )
    return count


async def get_author_info_openalex(
    id: str,
    include_xpac: bool = False,
    use_orcid: bool = False,
) -> dict:
    author_id = f"https://orcid.org/{normalize_orcid(id)}" if use_orcid else normalize_openalex_author_id(id)
    return await openalex_get_json(
        f"/authors/{author_id}",
        params={"select": AUTHOR_SELECT},
        include_xpac=include_xpac,
    )


async def get_author_stats(
    id: str,
    include_xpac: bool = False,
    use_orcid: bool = False,
) -> dict:
    author_id = f"https://orcid.org/{normalize_orcid(id)}" if use_orcid else normalize_openalex_author_id(id)
    return await openalex_get_json(
        f"/authors/{author_id}",
        params={"select": "cited_by_count,summary_stats"},
        include_xpac=include_xpac,
    )


async def get_author_summary(
    id: str,
    include_xpac: bool = False,
    use_orcid: bool = False,
) -> dict:
    data = await get_author_info_openalex(id, include_xpac=include_xpac, use_orcid=use_orcid)
    num_datasets = await get_author_num_datasets_openalex(
        id,
        include_xpac=include_xpac,
        use_orcid=use_orcid,
    )

    author = _author_response(data)
    author["num_datasets"] = num_datasets
    # OpenAlex no longer exposes `parsed_longest_name`; keep a null response field
    # for callers compiled against the first mockup-shaped API.
    author["parsed_longest_name"] = None
    return author
