from fastapi import APIRouter, HTTPException

from src.services.openalex.authors import get_author_info_openalex

router = APIRouter()

@router.get("/id/{openalex_id}")
async def get_author_by_openalex_id(openalex_id: str):
    author = await get_author_info_openalex(openalex_id)

    if author is None:
        raise HTTPException(status_code=404, detail="Author not found")

    return author


@router.get("/orcid/{orcid}")
async def get_author_by_orcid(orcid: str):
    author = await get_author_info_openalex(orcid)

    if author is None:
        raise HTTPException(status_code=404, detail="Author not found")

    return author