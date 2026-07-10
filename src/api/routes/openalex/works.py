from fastapi import APIRouter

from src.services.openalex.works import (
    get_citing_works_openalex,
    get_datasets_by_researcher_openalex,
    work_to_response,
)

router = APIRouter()


@router.get("/id/{openalex_id}/datasets")
async def get_author_datasets(openalex_id: str):
    datasets, _domain_counts, _pub_counts = await get_datasets_by_researcher_openalex(openalex_id)
    results = [work_to_response(dataset) for dataset in datasets]
    return {"num_datasets": len(datasets), "results": results}


@router.get("/works/{work_id}/cited-by")
async def get_work_citations(work_id: str):
    works = await get_citing_works_openalex(work_id)
    results = [work_to_response(work) for work in works]
    return {"num_works": len(works), "results": results}
