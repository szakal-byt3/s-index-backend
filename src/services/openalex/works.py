from src.core.enums import DataJournal
from src.core.http import get_http_client
from src.models.author import Author
from src.models.work import Work
from src.utils.ids import remove_id_url_prefix

OPENALEX_BASE_URL = "https://api.openalex.org"
DOMAIN_COUNT_KEYS = [
    "Life Sciences",
    "Social Sciences",
    "Physical Sciences",
    "Health Sciences",
]


def _include_xpac_param(include_xpac: bool) -> str:
    return "include_xpac=true&" if include_xpac else ""


def _empty_domain_counts() -> dict[str, int]:
    return {**{domain: 0 for domain in DOMAIN_COUNT_KEYS}, "no_domain": 0}


def _empty_data_journal_counts() -> dict[DataJournal, int]:
    return {journal: 0 for journal in DataJournal}


def _map_openalex_author(authorship: dict) -> Author:
    author = authorship.get("author", {})
    return Author(
        openalex_id=remove_id_url_prefix(author.get("id")),
        orcid=remove_id_url_prefix(author.get("orcid")),
        names={"display_name": author.get("display_name")},
    )


def map_openalex_work(work: dict) -> Work:
    return Work(
        id=remove_id_url_prefix(work.get("id")),
        doi=work.get("doi") or work.get("ids", {}).get("doi"),
        title=work.get("title"),
        type=work.get("type"),
        authors=[_map_openalex_author(author) for author in work.get("authorships", [])],
    )


def work_to_response(work: Work) -> dict:
    return {
        "id": work.id,
        "doi": work.doi,
        "title": work.title,
        "type": work.type,
        "authors": work.authors,
    }


def _update_domain_counts(work: dict, domain_counts: dict[str, int]) -> None:
    domain = (
        work.get("primary_topic")
        and work["primary_topic"].get("domain")
        and work["primary_topic"]["domain"].get("display_name")
    )
    if domain in domain_counts:
        domain_counts[domain] += 1
    else:
        domain_counts["no_domain"] += 1


def _update_data_journal_counts(work: dict, data_journal_counts: dict[DataJournal, int]) -> None:
    publisher = work.get("primary_location") and work["primary_location"].get("id")
    if publisher is None:
        return

    for journal in DataJournal:
        if publisher == journal.value:
            data_journal_counts[journal] += 1
            break


async def get_datasets_by_researcher_openalex(
    id: str,
    include_xpac: bool = False,
    use_orcid: bool = False,
) -> tuple[list[Work], dict[str, int], dict[DataJournal, int]]:
    xpac = _include_xpac_param(include_xpac)
    cursor = "*"
    id_type = "orcid" if use_orcid else "id"
    domain_counts = _empty_domain_counts()
    data_journal_counts = _empty_data_journal_counts()
    datasets: list[Work] = []
    client = get_http_client()

    while True:
        url = (
            f"{OPENALEX_BASE_URL}/works?{xpac}"
            f"filter=author.{id_type}:{id},type:dataset,cited_by_count:>0"
            f"&per-page=200&cursor={cursor}"
        )
        res = await client.get(url)
        res.raise_for_status()
        data = res.json()
        cursor = data["meta"]["next_cursor"]

        for raw_dataset in data.get("results", []):
            _update_domain_counts(raw_dataset, domain_counts)
            _update_data_journal_counts(raw_dataset, data_journal_counts)
            datasets.append(map_openalex_work(raw_dataset))

        if cursor is None or not data.get("results"):
            break

    return datasets, domain_counts, data_journal_counts


async def get_citing_works_openalex(work_id: str, include_xpac: bool = False) -> list[Work]:
    xpac = _include_xpac_param(include_xpac)
    cursor = "*"
    works: list[Work] = []
    client = get_http_client()

    while True:
        url = (
            f"{OPENALEX_BASE_URL}/works?{xpac}filter=cites:{work_id}&per-page=200"
            f"&select=id,doi,title,type,authorships,primary_topic&cursor={cursor}"
        )
        res = await client.get(url)
        res.raise_for_status()
        data = res.json()
        cursor = data["meta"]["next_cursor"]

        works.extend(map_openalex_work(raw_work) for raw_work in data.get("results", []))

        if cursor is None or not data.get("results"):
            break

    return works
