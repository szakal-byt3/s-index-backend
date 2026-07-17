from src.core.aio import gather_cancelling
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

# OpenAlex rejects filters with more than ~50 OR'd values; stay under that.
PUB_CHECK_BATCH_SIZE = 40


def is_publication(work_type: str | None) -> bool:
    return work_type in PUBLICATION_TYPES


async def _any_direct_publication(ids: list[str]) -> bool:
    pub_filter = "|".join(PUBLICATION_TYPES)
    data = await openalex_get_json(
        "/works",
        params={
            "filter": f"cites:{'|'.join(ids)},type:{pub_filter}",
            "per_page": 1,
            "select": "id,doi,type",
        },
        include_xpac=True,
        bulk=True,
    )
    return bool(data.get("results"))


async def _positive_subset(ids: list[str]) -> set[str]:
    if not await _any_direct_publication(ids):
        return set()
    if len(ids) == 1:
        return {ids[0]}
    mid = len(ids) // 2
    left, right = await gather_cancelling(
        _positive_subset(ids[:mid]),
        _positive_subset(ids[mid:]),
    )
    return left | right


async def datasets_with_direct_publication(ids: list[str]) -> set[str]:
    """Subset of the given dataset ids that at least one publication cites.

    Group-tested: one OR-filter query asks whether *any* id in a batch has a
    citing publication, and only positive batches split further. Most citing
    datasets (e.g. CCDC crystal-structure clusters, hundreds per author) have
    no citing publication at all, so this takes far fewer requests than one
    query per id — the per-id version alone used to push heavy authors past
    the calculation timeout.
    """
    unique_ids = list(dict.fromkeys(ids))
    if not unique_ids:
        return set()
    batches = [
        unique_ids[start : start + PUB_CHECK_BATCH_SIZE]
        for start in range(0, len(unique_ids), PUB_CHECK_BATCH_SIZE)
    ]
    results = await gather_cancelling(*(_positive_subset(batch) for batch in batches))
    return set().union(*results)
