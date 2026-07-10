import httpx

from src.core.http import get_http_client
from src.utils.ids import remove_id_url_prefix

OPENALEX_BASE_URL = "https://api.openalex.org"


def _include_xpac_param(include_xpac: bool) -> str:
    return "include_xpac=true&" if include_xpac else ""


async def check_for_openalex_id(orcid: str) -> str | None:
    client = get_http_client()
    url = f"{OPENALEX_BASE_URL}/authors/https://orcid.org/{orcid}?select=id,orcid"

    try:
        res = await client.get(url)
        res.raise_for_status()
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            return None
        raise

    data = res.json()
    return remove_id_url_prefix(data.get("id"))


async def get_author_num_datasets_openalex(
    id: str,
    include_xpac: bool = False,
    use_orcid: bool = False,
) -> int:
    xpac = _include_xpac_param(include_xpac)
    id_type = "orcid" if use_orcid else "id"
    url = (
        f"{OPENALEX_BASE_URL}/works?{xpac}"
        f"filter=author.{id_type}:{id},type:dataset&per-page=1&select=id"
    )
    client = get_http_client()
    res = await client.get(url)
    res.raise_for_status()
    return res.json()["meta"]["count"]


async def get_author_info_openalex(
    id: str,
    include_xpac: bool = False,
    use_orcid: bool = False,
) -> dict:
    xpac = _include_xpac_param(include_xpac)
    author_id = f"https://orcid.org/{id}" if use_orcid else id
    url = f"{OPENALEX_BASE_URL}/authors/{author_id}?{xpac}".rstrip("?")
    client = get_http_client()
    res = await client.get(url)
    res.raise_for_status()
    return res.json()


async def get_author_stats(
    id: str,
    include_xpac: bool = False,
    use_orcid: bool = False,
) -> dict:
    xpac = _include_xpac_param(include_xpac)
    author_id = f"https://orcid.org/{id}" if use_orcid else id
    url = f"{OPENALEX_BASE_URL}/authors/{author_id}?{xpac}select=cited_by_count,summary_stats"
    client = get_http_client()
    res = await client.get(url)
    res.raise_for_status()
    return res.json()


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

    return {
        "openalex_id": remove_id_url_prefix(data.get("id")),
        "orcid": remove_id_url_prefix(data.get("orcid")),
        "longest_name": data.get("longest_name"),
        "num_datasets": num_datasets,
        "cited_by_count": data.get("cited_by_count"),
        "summary_stats": data.get("summary_stats"),
        "parsed_longest_name": data.get("parsed_longest_name"),
    }
