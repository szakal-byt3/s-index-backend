import random

from src.core.http import get_http_client
from src.services.openalex.authors import check_for_openalex_id
from src.utils.ids import remove_id_url_prefix

OPENALEX_BASE_URL = "https://api.openalex.org"
NULL_AUTHOR_ID = "A9999999999"


def _include_xpac_param(include_xpac: bool) -> str:
    return "include_xpac=true&" if include_xpac else ""


def _basic_author_response(author: dict) -> dict:
    return {
        "openalex_id": remove_id_url_prefix(author["author"].get("id")),
        "orcid": remove_id_url_prefix(author["author"].get("orcid")),
        "raw_name": author.get("raw_author_name"),
        "display_name": author["author"].get("display_name"),
    }


async def get_sample_unfiltered(sample: int, per_page: int, include_xpac: bool = False) -> dict:
    xpac = _include_xpac_param(include_xpac)
    url = (
        f"{OPENALEX_BASE_URL}/works?{xpac}"
        f"filter=type:types/dataset,authors_count:>0&sample={sample}&per-page={per_page}"
    )
    client = get_http_client()
    res = await client.get(url)
    res.raise_for_status()
    return res.json()


async def get_sample(target_sample_size: int, seed: int, include_xpac: bool = False) -> list[dict]:
    max_sample = 10_000
    sample_factor = 2
    sample = target_sample_size * sample_factor
    if sample > max_sample:
        raise ValueError(f"Please keep target sample size <= {max_sample // sample_factor}")

    xpac = _include_xpac_param(include_xpac)
    researchers_by_id: dict[str, dict] = {}
    client = get_http_client()
    cur_page = 1
    per_page = 200
    last_page = -(-sample // per_page)

    while len(researchers_by_id) < target_sample_size:
        url = (
            f"{OPENALEX_BASE_URL}/works?{xpac}"
            f"filter=type:types/dataset,authors_count:>0&sample={sample}&seed={seed}"
            f"&per-page={per_page}&page={cur_page}&select=authorships"
        )
        res = await client.get(url)
        res.raise_for_status()
        data = res.json()

        for result in data.get("results", []):
            indexes_with_ids = []
            for i, authorship in enumerate(result.get("authorships", [])):
                cur_author_id = remove_id_url_prefix(authorship["author"].get("id"))
                cur_author_orcid = remove_id_url_prefix(authorship["author"].get("orcid"))

                if cur_author_id == NULL_AUTHOR_ID:
                    continue

                if cur_author_id is not None:
                    indexes_with_ids.append(i)
                elif cur_author_orcid is not None:
                    id_check = await check_for_openalex_id(cur_author_orcid)
                    if id_check is not None:
                        authorship["author"]["id"] = id_check
                        indexes_with_ids.append(i)

            if not indexes_with_ids:
                continue

            author = result["authorships"][random.choice(indexes_with_ids)]
            author_response = _basic_author_response(author)
            openalex_id = author_response["openalex_id"]
            if openalex_id:
                researchers_by_id[openalex_id] = author_response

        cur_page += 1
        if cur_page > last_page or not data.get("results"):
            break

    return list(researchers_by_id.values())


async def get_orcid_sample(sample: int = 20, per_page: int = 20) -> list[dict]:
    data = await get_sample_unfiltered(sample, per_page)
    researchers_by_orcid: dict[str, dict] = {}

    for result in data.get("results", []):
        for author in result.get("authorships", []):
            orcid = remove_id_url_prefix(author["author"].get("orcid"))
            if orcid is not None:
                researchers_by_orcid[orcid] = _basic_author_response(author)

    return list(researchers_by_orcid.values())


async def get_random_orcid_sample_unfiltered(sample: int = 20, per_page: int = 20) -> list[dict]:
    data = await get_sample_unfiltered(sample, per_page)
    researchers_by_orcid: dict[str, dict] = {}

    for result in data.get("results", []):
        indexes_with_orcids = [
            i
            for i, authorship in enumerate(result.get("authorships", []))
            if authorship["author"].get("orcid") is not None
        ]
        if not indexes_with_orcids:
            continue

        author = result["authorships"][random.choice(indexes_with_orcids)]
        orcid = remove_id_url_prefix(author["author"].get("orcid"))
        if orcid:
            researchers_by_orcid[orcid] = _basic_author_response(author)

    return list(researchers_by_orcid.values())


async def get_random_id_sample_unfiltered(sample: int = 20, per_page: int = 20) -> list[dict]:
    data = await get_sample_unfiltered(sample, per_page)
    researchers_by_id: dict[str, dict] = {}

    for result in data.get("results", []):
        authorships = result.get("authorships", [])
        indexes_with_ids = [
            i
            for i, authorship in enumerate(authorships)
            if remove_id_url_prefix(authorship["author"].get("id")) not in (None, NULL_AUTHOR_ID)
        ]
        if not indexes_with_ids:
            continue

        author = authorships[random.choice(indexes_with_ids)]
        author_response = _basic_author_response(author)
        author_response["team_size"] = len(authorships)
        openalex_id = author_response["openalex_id"]
        if openalex_id:
            researchers_by_id[openalex_id] = author_response

    return list(researchers_by_id.values())
