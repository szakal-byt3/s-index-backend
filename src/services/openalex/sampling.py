import random

from src.services.openalex.authors import check_for_openalex_id
from src.services.openalex.client import openalex_get_json
from src.utils.ids import remove_id_url_prefix

NULL_AUTHOR_ID = "A9999999999"


def _basic_author_response(author: dict) -> dict:
    return {
        "openalex_id": remove_id_url_prefix(author["author"].get("id")),
        "orcid": remove_id_url_prefix(author["author"].get("orcid")),
        "raw_name": author.get("raw_author_name"),
        "display_name": author["author"].get("display_name"),
    }


async def get_sample_unfiltered(sample: int, per_page: int, include_xpac: bool = False) -> dict:
    return await openalex_get_json(
        "/works",
        params={
            "filter": "type:types/dataset,authors_count:>0",
            "sample": sample,
            "per_page": per_page,
        },
        include_xpac=include_xpac,
    )


async def get_sample(target_sample_size: int, seed: int, include_xpac: bool = False) -> list[dict]:
    sample = target_sample_size * 2
    researchers_by_id: dict[str, dict] = {}
    cur_page = 1
    per_page = 200
    last_page = -(-sample // per_page)
    # Local generator: the same seed picks the same author per work, and
    # concurrent requests don't perturb each other through the global RNG.
    rng = random.Random(seed)

    while len(researchers_by_id) < target_sample_size:
        data = await openalex_get_json(
            "/works",
            params={
                "filter": "type:types/dataset,authors_count:>0",
                "sample": sample,
                "seed": seed,
                "per_page": per_page,
                "page": cur_page,
                "select": "authorships",
            },
            include_xpac=include_xpac,
        )

        for result in data.get("results", []):
            if len(researchers_by_id) >= target_sample_size:
                break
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

            author = result["authorships"][rng.choice(indexes_with_ids)]
            author_response = _basic_author_response(author)
            openalex_id = author_response["openalex_id"]
            if openalex_id:
                researchers_by_id[openalex_id] = author_response

        cur_page += 1
        if cur_page > last_page or not data.get("results"):
            break

    return list(researchers_by_id.values())


# TODO(post-demo): the three helpers below are near-copies of the same
# fetch -> pick author -> dedupe routine, serving legacy endpoints the frontend
# no longer calls. Fold them into one parameterized function or retire the
# endpoints (they're documented in the README, so removal is a breaking change).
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
