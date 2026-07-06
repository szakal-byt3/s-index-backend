from fastapi import APIRouter

from src.services.openalex.works import (
    get_datasets_by_researcher_openalex,
    get_citing_works_openalex,
)

router = APIRouter()

@router.get("/id/{openalex_id}/datasets")
async def get_author_datasets(openalex_id: str):
    return await get_datasets_by_researcher_openalex(openalex_id)


@router.get("/works/{work_id}/cited_by")
async def get_work_citations(work_id: str):
    return await get_citing_works_openalex(work_id)