from fastapi import APIRouter, HTTPException

from src.services.openalex.authors import get_author_summary

router = APIRouter()


@router.get("/id/{openalex_id}")
async def get_author_by_openalex_id(openalex_id: str):
    try:
        return await get_author_summary(openalex_id)
    except Exception as exc:
        # Keep route-level translation to HTTP errors here; service functions should not know about FastAPI.
        raise HTTPException(status_code=404, detail="Author not found") from exc


@router.get("/orcid/{orcid}")
async def get_author_by_orcid(orcid: str):
    try:
        return await get_author_summary(orcid, use_orcid=True)
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Author not found") from exc
