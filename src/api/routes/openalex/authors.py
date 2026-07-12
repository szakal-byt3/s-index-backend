from fastapi import APIRouter, Query

from src.services.openalex.authors import get_author_summary, search_authors_by_name
from src.services.s_index.calculator import calculate_s_index_for_author

router = APIRouter()


@router.get("/authors/search")
async def search_authors(q: str = Query(..., min_length=2), per_page: int = Query(10, ge=1, le=25)):
    return await search_authors_by_name(q, per_page=per_page)


@router.get("/authors/id/{openalex_id:path}/detail")
async def get_author_detail_by_openalex_id(openalex_id: str):
    return await calculate_s_index_for_author(openalex_id)


@router.get("/authors/orcid/{orcid:path}/detail")
async def get_author_detail_by_orcid(orcid: str):
    return await calculate_s_index_for_author(orcid, use_orcid=True)


@router.get("/authors/id/{openalex_id:path}")
@router.get("/id/{openalex_id:path}")
async def get_author_by_openalex_id(openalex_id: str):
    return await get_author_summary(openalex_id)


@router.get("/authors/orcid/{orcid:path}")
@router.get("/orcid/{orcid:path}")
async def get_author_by_orcid(orcid: str):
    return await get_author_summary(orcid, use_orcid=True)
