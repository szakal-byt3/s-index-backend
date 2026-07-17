import logging
from dataclasses import dataclass

from src.core.aio import gather_cancelling
from src.core.enums import DataJournal
from src.models.author import Author
from src.models.work import Work
from src.services.openalex.authors import (
    _institution_response,
    normalize_openalex_author_id,
    normalize_orcid,
)
from src.services.openalex.client import (
    OpenAlexError,
    OpenAlexUpstreamError,
    openalex_get_json,
)
from src.utils.ids import remove_id_url_prefix

logger = logging.getLogger("s_index.openalex")

# OpenAlex supports at most 100 records per page and 10,000 records through
# basic page-based pagination. Deeper result sets require sequential cursors,
# which cannot reliably finish inside this API's 55-second request deadline.
MAX_WORK_PAGES = 100
WORKS_PER_PAGE = 100

DOMAIN_COUNT_KEYS = [
    "Life Sciences",
    "Social Sciences",
    "Physical Sciences",
    "Health Sciences",
]

WORK_SELECT = ",".join(
    [
        "id",
        "doi",
        "title",
        "display_name",
        "type",
        "authorships",
        "cited_by_count",
        "publication_year",
        "publication_date",
        "primary_topic",
        "primary_location",
        "locations",
        "open_access",
        "ids",
    ]
)


@dataclass(frozen=True)
class CitingWorksPage:
    works: list[Work]
    total_count: int
    truncated: bool


class WorkResultSetTooLargeError(OpenAlexError):
    """A complete result cannot be calculated within the live API's paging bound."""

    status_code = 422
    source = "s-index-api"
    error_code = "result_set_too_large"
    failure_hint = (
        "This record needs an offline or background calculation; the API did not return a partial score."
    )

    def __init__(self, total_count: int, max_results: int) -> None:
        super().__init__(
            f"The OpenAlex query matched {total_count:,} works; live calculations support at most "
            f"{max_results:,}.",
            endpoint="/works",
        )
        self.total_count = total_count
        self.max_results = max_results


def _empty_domain_counts() -> dict[str, int]:
    return {**{domain: 0 for domain in DOMAIN_COUNT_KEYS}, "no_domain": 0}


def _empty_data_journal_counts() -> dict[DataJournal, int]:
    return {journal: 0 for journal in DataJournal}


def author_response_from_authorship(authorship: dict) -> dict:
    author = authorship.get("author", {}) or {}
    institutions = [
        _institution_response(institution)
        for institution in authorship.get("institutions", [])
        if institution
    ]
    return {
        "openalex_id": remove_id_url_prefix(author.get("id")),
        "orcid": remove_id_url_prefix(author.get("orcid")),
        "display_name": author.get("display_name") or authorship.get("raw_author_name"),
        "raw_author_name": authorship.get("raw_author_name"),
        "institutions": institutions,
        "institution": institutions[0] if institutions else None,
    }


def _map_openalex_author(authorship: dict) -> Author:
    author = authorship.get("author", {}) or {}
    return Author(
        openalex_id=remove_id_url_prefix(author.get("id")),
        orcid=remove_id_url_prefix(author.get("orcid")),
        names={
            "display_name": author.get("display_name") or authorship.get("raw_author_name"),
            "raw_author_name": authorship.get("raw_author_name"),
        },
    )


def _topic_response(raw_work: dict) -> dict | None:
    topic = raw_work.get("primary_topic")
    if not topic:
        return None
    return {
        "id": remove_id_url_prefix(topic.get("id")),
        "display_name": topic.get("display_name"),
        "field": (topic.get("field") or {}).get("display_name"),
        "subfield": (topic.get("subfield") or {}).get("display_name"),
        "domain": (topic.get("domain") or {}).get("display_name"),
    }


def _landing_page_url(raw_work: dict) -> str | None:
    primary_location = raw_work.get("primary_location") or {}
    source = primary_location.get("source") or {}
    return (
        primary_location.get("landing_page_url")
        or raw_work.get("ids", {}).get("doi")
        or source.get("homepage_url")
    )


def map_openalex_work(work: dict) -> Work:
    return Work(
        id=remove_id_url_prefix(work.get("id")),
        doi=work.get("doi") or work.get("ids", {}).get("doi"),
        title=work.get("title") or work.get("display_name"),
        type=work.get("type"),
        authors=[_map_openalex_author(author) for author in work.get("authorships", [])],
        publication_year=work.get("publication_year"),
        cited_by_count=work.get("cited_by_count"),
    )


def work_to_response(work: Work) -> dict:
    return {
        "id": work.id,
        "doi": work.doi,
        "title": work.title,
        "type": work.type,
        "publication_year": work.publication_year,
        "cited_by_count": work.cited_by_count,
        "authors": [
            {
                "openalex_id": author.openalex_id,
                "orcid": author.orcid,
                "display_name": author.names.get("display_name"),
                "raw_author_name": author.names.get("raw_author_name"),
            }
            for author in work.authors
        ],
    }


def raw_work_to_response(raw_work: dict) -> dict:
    topic = _topic_response(raw_work)
    primary_location = raw_work.get("primary_location") or {}
    source = primary_location.get("source") or {}
    return {
        "id": remove_id_url_prefix(raw_work.get("id")),
        "doi": raw_work.get("doi") or raw_work.get("ids", {}).get("doi"),
        "title": raw_work.get("title") or raw_work.get("display_name"),
        "type": raw_work.get("type"),
        "publication_year": raw_work.get("publication_year"),
        "publication_date": raw_work.get("publication_date"),
        "cited_by_count": raw_work.get("cited_by_count"),
        "authors": [author_response_from_authorship(a) for a in raw_work.get("authorships", [])],
        "primary_topic": topic,
        "domain": topic.get("domain") if topic else None,
        "field": topic.get("field") if topic else None,
        "source": {
            "id": remove_id_url_prefix(source.get("id")),
            "display_name": source.get("display_name"),
            "type": source.get("type"),
        }
        if source
        else None,
        "landing_page_url": _landing_page_url(raw_work),
        "open_access": raw_work.get("open_access") or {},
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
    primary_location = work.get("primary_location") or {}
    source = primary_location.get("source") or {}
    source_id = source.get("id") or primary_location.get("id")
    if source_id is None:
        return

    for journal in DataJournal:
        if source_id == journal.value:
            data_journal_counts[journal] += 1
            break


async def _fetch_work_results(
    filter_: str,
    include_xpac: bool,
    max_pages: int = MAX_WORK_PAGES,
    *,
    allow_truncated: bool = False,
) -> tuple[list[dict], int, bool]:
    """Fetch /works results without silently weakening calculation accuracy.

    Pages are numbered and fetched concurrently (the client caps global
    concurrency): heavy authors/datasets need dozens of pages, and walking
    them one cursor at a time is what used to blow the calculation timeout.
    Exact callers raise when the basic-paging ceiling is exceeded; browse-only
    callers may opt into an explicitly labelled partial result.
    """

    def page_params(page: int) -> dict:
        return {
            "filter": filter_,
            "per_page": WORKS_PER_PAGE,
            "page": page,
            "select": WORK_SELECT,
        }

    first = await openalex_get_json("/works", params=page_params(1), include_xpac=include_xpac, bulk=True)
    results = list(first.get("results", []))
    count = (first.get("meta") or {}).get("count")
    if count is None:
        raise OpenAlexUpstreamError(
            "OpenAlex response is missing meta.count",
            endpoint="/works",
        )

    max_results = max_pages * WORKS_PER_PAGE
    truncated = count > max_results
    if truncated:
        logger.warning(
            "openalex_pagination_limit filter=%s max_pages=%d count=%d allow_truncated=%s",
            filter_,
            max_pages,
            count,
            allow_truncated,
        )
        if not allow_truncated:
            raise WorkResultSetTooLargeError(count, max_results)

    returned_count = min(count, max_results)
    total_pages = min(-(-returned_count // WORKS_PER_PAGE), max_pages)
    remaining = await gather_cancelling(
        *(
            openalex_get_json("/works", params=page_params(page), include_xpac=include_xpac, bulk=True)
            for page in range(2, total_pages + 1)
        )
    )
    for data in remaining:
        results.extend(data.get("results", []))
    return results, count, truncated


def _researcher_datasets_filter(id: str, use_orcid: bool) -> str:
    normalized_id = normalize_orcid(id) if use_orcid else normalize_openalex_author_id(id)
    id_filter = "authorships.author.orcid" if use_orcid else "authorships.author.id"
    return f"{id_filter}:{normalized_id},type:dataset,cited_by_count:>0"


async def get_datasets_by_researcher_openalex(
    id: str,
    include_xpac: bool = False,
    use_orcid: bool = False,
) -> tuple[list[Work], dict[str, int], dict[DataJournal, int]]:
    domain_counts = _empty_domain_counts()
    data_journal_counts = _empty_data_journal_counts()
    datasets: list[Work] = []

    raw_datasets, _total_count, _truncated = await _fetch_work_results(
        _researcher_datasets_filter(id, use_orcid),
        include_xpac,
    )
    for raw_dataset in raw_datasets:
        _update_domain_counts(raw_dataset, domain_counts)
        _update_data_journal_counts(raw_dataset, data_journal_counts)
        datasets.append(map_openalex_work(raw_dataset))

    return datasets, domain_counts, data_journal_counts


async def get_citing_works_openalex(
    work_id: str,
    include_xpac: bool = False,
    max_pages: int = MAX_WORK_PAGES,
) -> list[Work]:
    page = await get_citing_works_page_openalex(
        work_id,
        include_xpac=include_xpac,
        max_pages=max_pages,
    )
    return page.works


async def get_citing_works_page_openalex(
    work_id: str,
    include_xpac: bool = False,
    max_pages: int = MAX_WORK_PAGES,
    *,
    allow_truncated: bool = False,
) -> CitingWorksPage:
    raw_works, total_count, truncated = await _fetch_work_results(
        f"cites:{work_id}",
        include_xpac,
        max_pages=max_pages,
        allow_truncated=allow_truncated,
    )
    return CitingWorksPage(
        works=[map_openalex_work(raw_work) for raw_work in raw_works],
        total_count=total_count,
        truncated=truncated,
    )


async def get_work_detail_openalex(work_id: str, include_xpac: bool = False) -> dict:
    return await openalex_get_json(
        f"/works/{work_id}",
        params={"select": WORK_SELECT},
        include_xpac=include_xpac,
    )


async def get_random_dataset_openalex(include_xpac: bool = False) -> dict | None:
    data = await openalex_get_json(
        "/works",
        params={
            "filter": "type:dataset,cited_by_count:>0,authors_count:>0",
            "sample": 1,
            "per_page": 1,
            "select": WORK_SELECT,
        },
        include_xpac=include_xpac,
    )
    results = data.get("results", [])
    return raw_work_to_response(results[0]) if results else None
