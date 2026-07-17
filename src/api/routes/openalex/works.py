from fastapi import APIRouter, HTTPException

from src.services.openalex.works import (
    get_citing_works_openalex,
    get_datasets_by_researcher_openalex,
    get_random_dataset_openalex,
    get_work_detail_openalex,
    map_openalex_work,
    raw_work_to_response,
    work_to_response,
)
from src.services.s_index.calculator import calculate_dataset_s_index_detail, with_calculation_timeout

router = APIRouter()

# The cited-by endpoint returns the full citation list and is not used by the
# frontend, so cap it well below the calculation paths' 50-page ceiling: a
# 10,000-work response also stalls the event loop while it serializes.
CITED_BY_MAX_PAGES = 10


@router.get("/id/{openalex_id:path}/datasets")
async def get_author_datasets(openalex_id: str):
    datasets, _domain_counts, _pub_counts = await with_calculation_timeout(
        get_datasets_by_researcher_openalex(openalex_id),
        "This author's datasets took too long to fetch. Please try again.",
    )
    results = [work_to_response(dataset) for dataset in datasets]
    return {"num_datasets": len(datasets), "results": results}


@router.get("/works/random-dataset")
async def get_random_dataset():
    dataset = await get_random_dataset_openalex()
    if dataset is None:
        raise HTTPException(status_code=404, detail="No dataset found")
    return dataset


async def _dataset_detail(work_id: str) -> dict:
    raw_work = await get_work_detail_openalex(work_id)
    dataset = map_openalex_work(raw_work)
    detail = raw_work_to_response(raw_work)
    s_index_detail = await calculate_dataset_s_index_detail(dataset)
    detail["s_index"] = s_index_detail["s_index"]
    detail["enabled_researchers"] = s_index_detail["enabled_researchers"]
    return detail


@router.get("/works/{work_id:path}/dataset-detail")
async def get_dataset_detail(work_id: str):
    # The deadline covers the initial work fetch too, not just the calculation,
    # so the route as a whole answers before nginx's 60s proxy timeout.
    return await with_calculation_timeout(
        _dataset_detail(work_id),
        "This dataset took too long to compute. Please try again.",
    )


@router.get("/works/{work_id:path}/cited-by")
async def get_work_citations(work_id: str):
    works = await with_calculation_timeout(
        get_citing_works_openalex(work_id, max_pages=CITED_BY_MAX_PAGES),
        "This work's citation list took too long to fetch. Please try again.",
    )
    results = [work_to_response(work) for work in works]
    return {"num_works": len(works), "results": results}


@router.get("/works/{work_id:path}")
async def get_work_detail(work_id: str):
    raw_work = await get_work_detail_openalex(work_id)
    return raw_work_to_response(raw_work)
