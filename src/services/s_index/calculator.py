import asyncio
import logging
from typing import Awaitable, Callable

from src.core.aio import gather_cancelling
from src.core.enums import DataJournal
from src.models.work import Work
from src.services.openalex.authors import (
    get_author_num_datasets_openalex,
    get_author_stats,
    get_author_summary,
    normalize_openalex_author_id,
    normalize_orcid,
)
from src.services.openalex.client import OpenAlexError
from src.services.openalex.sampling import get_sample
from src.services.openalex.works import (
    get_citing_works_openalex,
    get_datasets_by_researcher_openalex,
    work_to_response,
)
from src.services.s_index.publication_filter import (
    datasets_with_direct_publication,
    is_publication,
)

# Just under nginx's default proxy_read_timeout (60s): prod fronts uvicorn with
# an nginx config we cannot change, so the backend must answer first or users
# get nginx's HTML 504 instead of this API's JSON error.
CALCULATION_TIMEOUT_SECONDS = 55
logger = logging.getLogger("s_index.calculator")


class CalculationTimeoutError(OpenAlexError):
    """The full s-index fan-out took too long; surface a clean 504 instead of hanging."""

    status_code = 504
    source = "s-index-api"
    error_code = "calculation_timeout"


async def with_calculation_timeout(coro, message: str):
    # asyncio.wait_for rather than asyncio.timeout: the deployment target's
    # Python version is unknown, and asyncio.timeout needs 3.11+.
    try:
        return await asyncio.wait_for(coro, timeout=CALCULATION_TIMEOUT_SECONDS)
    except asyncio.TimeoutError as exc:
        raise CalculationTimeoutError(message) from exc


_inflight_calculations: dict[tuple, asyncio.Task] = {}
_inflight_waiters: dict[asyncio.Task, int] = {}


async def _coalesce_calculation(key: tuple, factory: Callable[[], Awaitable]) -> dict:
    """Share one in-flight calculation among concurrent identical requests.

    Starlette does not cancel a handler when its client disconnects, so an
    impatient refresh of a slow author page would otherwise start a second
    full OpenAlex fan-out while the abandoned one runs on. The calculation
    runs as a detached task owning its own timeout, so no single requester's
    disconnect or cancellation affects the other waiters.
    """
    task = _inflight_calculations.get(key)
    if task is None or task.done():
        task = asyncio.create_task(factory())
        _inflight_calculations[key] = task
        _inflight_waiters[task] = 0

        def _evict(finished: asyncio.Task, key: tuple = key) -> None:
            if _inflight_calculations.get(key) is finished:
                del _inflight_calculations[key]
            waiter_count = _inflight_waiters.pop(finished, 0)
            if finished.cancelled():
                return
            error = finished.exception()
            if error is not None and waiter_count == 0:
                logger.error(
                    "detached_calculation_failed key=%r",
                    key,
                    exc_info=(type(error), error, error.__traceback__),
                )

        task.add_done_callback(_evict)
    _inflight_waiters[task] = _inflight_waiters.get(task, 0) + 1
    try:
        # asyncio.wait does not propagate cancellation to the supplied task.
        # This preserves the calculation without asyncio.shield's Python 3.14
        # "exception in shielded future" warning when the last waiter leaves.
        await asyncio.wait((task,))
        return task.result()
    finally:
        remaining_waiters = _inflight_waiters.get(task, 1) - 1
        if remaining_waiters > 0:
            _inflight_waiters[task] = remaining_waiters
        else:
            _inflight_waiters.pop(task, None)


def get_dataset_author_ids(work: Work) -> set[str]:
    return {author.openalex_id for author in work.authors if author.openalex_id}


def _source_work_ref(source_work: Work) -> dict:
    return {
        "id": source_work.id,
        "doi": source_work.doi,
        "title": source_work.title,
        "type": source_work.type,
        "publication_year": source_work.publication_year,
    }


def _author_to_enabled_response(author, source_work: Work) -> dict:
    return {
        "openalex_id": author.openalex_id,
        "orcid": author.orcid,
        "display_name": author.names.get("display_name") or author.names.get("raw_author_name"),
        "raw_author_name": author.names.get("raw_author_name"),
        "source_works": [_source_work_ref(source_work)],
    }


def _merge_enabled_researcher(existing: dict, source_work: Work) -> None:
    if not any(work["id"] == source_work.id for work in existing["source_works"]):
        existing["source_works"].append(_source_work_ref(source_work))


async def _qualifying_citing_works(dataset_id: str, include_xpac: bool = False) -> list[Work]:
    citing_works = await get_citing_works_openalex(dataset_id, include_xpac)

    # A citing dataset only qualifies if something published cites it.
    dataset_ids = [work.id for work in citing_works if work.type == "dataset"]
    qualified_dataset_ids = await datasets_with_direct_publication(dataset_ids)

    qualifying: list[Work] = []
    for work in citing_works:
        if work.type == "dataset":
            if work.id in qualified_dataset_ids:
                qualifying.append(work)
        elif is_publication(work.type):
            qualifying.append(work)

    return qualifying


async def get_enabled_researchers_for_dataset(
    dataset: Work,
    *,
    owner_openalex_id: str | None = None,
    include_xpac: bool = False,
) -> list[dict]:
    excluded_author_ids = get_dataset_author_ids(dataset)
    if owner_openalex_id:
        excluded_author_ids.add(owner_openalex_id)

    enabled_by_id: dict[str, dict] = {}
    for work in await _qualifying_citing_works(dataset.id, include_xpac=include_xpac):
        for author in work.authors:
            if not author.openalex_id or author.openalex_id in excluded_author_ids:
                continue

            if author.openalex_id not in enabled_by_id:
                enabled_by_id[author.openalex_id] = _author_to_enabled_response(author, work)
            else:
                _merge_enabled_researcher(enabled_by_id[author.openalex_id], work)

    return sorted(
        enabled_by_id.values(),
        key=lambda researcher: (researcher.get("display_name") or "").lower(),
    )


async def _enabled_lists_for_datasets(
    id: str,
    datasets: list[Work],
    include_xpac: bool,
) -> list[list[dict]]:
    return await gather_cancelling(
        *(
            get_enabled_researchers_for_dataset(
                dataset,
                owner_openalex_id=id,
                include_xpac=include_xpac,
            )
            for dataset in datasets
        )
    )


async def calculate_s_index(id: str, datasets: list[Work], include_xpac: bool = False) -> int:
    enabled_lists = await _enabled_lists_for_datasets(id, datasets, include_xpac)
    all_valid_users = {
        researcher["openalex_id"]
        for enabled in enabled_lists
        for researcher in enabled
        if researcher.get("openalex_id")
    }

    all_valid_users.discard(id)
    return len(all_valid_users)


async def calculate_s_index_breakdown(
    id: str,
    datasets: list[Work],
    include_xpac: bool = False,
) -> dict:
    dataset_results = []
    all_enabled_by_id: dict[str, dict] = {}

    # gather preserves input order, so aggregation below merges in the same
    # dataset order as the old sequential loop and output stays identical.
    enabled_lists = await _enabled_lists_for_datasets(id, datasets, include_xpac)

    for dataset, enabled in zip(datasets, enabled_lists):
        dataset_response = work_to_response(dataset)
        dataset_response["s_index"] = len(enabled)
        dataset_response["enabled_researchers"] = enabled
        dataset_results.append(dataset_response)

        for researcher in enabled:
            researcher_id = researcher.get("openalex_id")
            if not researcher_id:
                continue
            if researcher_id not in all_enabled_by_id:
                all_enabled_by_id[researcher_id] = {
                    **researcher,
                    "datasets": [
                        {
                            "id": dataset.id,
                            "title": dataset.title,
                            "doi": dataset.doi,
                        }
                    ],
                }
            else:
                existing = all_enabled_by_id[researcher_id]
                if not any(d["id"] == dataset.id for d in existing["datasets"]):
                    existing["datasets"].append(
                        {"id": dataset.id, "title": dataset.title, "doi": dataset.doi}
                    )
                for source_work in researcher.get("source_works", []):
                    if not any(w["id"] == source_work["id"] for w in existing["source_works"]):
                        existing["source_works"].append(source_work)

    enabled_researchers = sorted(
        all_enabled_by_id.values(),
        key=lambda researcher: (researcher.get("display_name") or "").lower(),
    )
    return {
        "s_index": len(enabled_researchers),
        "datasets": dataset_results,
        "enabled_researchers": enabled_researchers,
    }


async def calculate_dataset_s_index_detail(dataset: Work, include_xpac: bool = False) -> dict:
    def start() -> Awaitable[dict]:
        return with_calculation_timeout(
            _calculate_dataset_s_index_detail(dataset, include_xpac=include_xpac),
            "This dataset took too long to compute. Please try again.",
        )

    if dataset.id is None:
        return await start()
    return await _coalesce_calculation(("dataset", dataset.id, include_xpac), start)


async def _calculate_dataset_s_index_detail(dataset: Work, include_xpac: bool = False) -> dict:
    enabled = await get_enabled_researchers_for_dataset(dataset, include_xpac=include_xpac)
    dataset_response = work_to_response(dataset)
    dataset_response["s_index"] = len(enabled)
    dataset_response["enabled_researchers"] = enabled
    return dataset_response


async def calculate_s_index_for_sample(
    sample_size: int = 10,
    seed: int = 0,
) -> list[dict]:
    return await with_calculation_timeout(
        _calculate_s_index_for_sample(sample_size, seed),
        "This sample took too long to compute. Try again with a smaller sample_size.",
    )


async def _calculate_s_index_for_sample(
    sample_size: int,
    seed: int,
) -> list[dict]:
    authors = await get_sample(sample_size, seed)
    results: list[dict] = []

    for author in authors:
        openalex_id = author["openalex_id"]
        datasets, domain_counts, pub_counts = await get_datasets_by_researcher_openalex(openalex_id)
        s_index = await calculate_s_index(openalex_id, datasets)
        stats = await get_author_stats(openalex_id)
        num_datasets = await get_author_num_datasets_openalex(openalex_id)

        results.append(
            {
                "openalex_id": openalex_id,
                "orcid": author.get("orcid"),
                "name": author.get("display_name"),
                "s-index": s_index,
                "h-index": stats.get("summary_stats", {}).get("h_index"),
                "cited_by_count": stats.get("cited_by_count"),
                "num_datasets": num_datasets,
                "life_sciences": domain_counts["Life Sciences"],
                "social_sciences": domain_counts["Social Sciences"],
                "physical_sciences": domain_counts["Physical Sciences"],
                "health_sciences": domain_counts["Health Sciences"],
                "no_domain": domain_counts["no_domain"],
                "scientific_data_pubs": pub_counts[DataJournal.SCIENTIFIC_DATA_PUBS],
                "essd_pubs": pub_counts[DataJournal.ESSD_PUBS],
                "gigascience_pubs": pub_counts[DataJournal.GIGASCIENCE_PUBS],
                "bds_pubs": pub_counts[DataJournal.BDS_PUBS],
            }
        )

    return results


async def calculate_s_index_for_author(
    id: str,
    *,
    use_orcid: bool = False,
    include_xpac: bool = False,
) -> dict:
    normalized_id = normalize_orcid(id) if use_orcid else normalize_openalex_author_id(id)
    return await _coalesce_calculation(
        ("author", normalized_id, use_orcid, include_xpac),
        lambda: with_calculation_timeout(
            _calculate_s_index_for_author(id, use_orcid=use_orcid, include_xpac=include_xpac),
            "This author's record took too long to compute. Please try again.",
        ),
    )


async def _calculate_s_index_for_author(
    id: str,
    *,
    use_orcid: bool = False,
    include_xpac: bool = False,
) -> dict:
    author = await get_author_summary(
        id,
        include_xpac=include_xpac,
        use_orcid=use_orcid,
    )

    openalex_id = author["openalex_id"]

    datasets, domain_counts, pub_counts = await get_datasets_by_researcher_openalex(
        id,
        include_xpac=include_xpac,
        use_orcid=use_orcid,
    )

    breakdown = await calculate_s_index_breakdown(
        openalex_id,
        datasets,
        include_xpac=include_xpac,
    )

    return {
        "openalex_id": openalex_id,
        "orcid": author["orcid"],
        "name": author["longest_name"] or author["display_name"],
        "display_name": author["display_name"],
        "institution": author.get("institution"),
        "last_known_institutions": author.get("last_known_institutions", []),
        "domain": author.get("domain"),
        "field": author.get("field"),
        "topics": author.get("topics", []),
        "s-index": breakdown["s_index"],
        "s_index": breakdown["s_index"],
        # The author summary already carries stats (AUTHOR_SELECT includes
        # summary_stats/cited_by_count), so no separate get_author_stats fetch.
        "h-index": author["h_index"],
        "h_index": author["h_index"],
        "cited_by_count": author["cited_by_count"],
        "num_datasets": author["num_datasets"],
        "life_sciences": domain_counts["Life Sciences"],
        "social_sciences": domain_counts["Social Sciences"],
        "physical_sciences": domain_counts["Physical Sciences"],
        "health_sciences": domain_counts["Health Sciences"],
        "no_domain": domain_counts["no_domain"],
        "scientific_data_pubs": pub_counts[DataJournal.SCIENTIFIC_DATA_PUBS],
        "essd_pubs": pub_counts[DataJournal.ESSD_PUBS],
        "gigascience_pubs": pub_counts[DataJournal.GIGASCIENCE_PUBS],
        "bds_pubs": pub_counts[DataJournal.BDS_PUBS],
        "datasets": breakdown["datasets"],
        "enabled_researchers": breakdown["enabled_researchers"],
    }
