import random

from fastapi import APIRouter, HTTPException, Query

from src.services.openalex.sampling import (
    get_orcid_sample,
    get_random_id_sample_unfiltered,
    get_random_orcid_sample_unfiltered,
    get_sample,
)

router = APIRouter()


def _researcher_collection(researchers: list[dict]) -> dict:
    return {"count": len(researchers), "researchers": researchers}


@router.get("/orcid")
async def get_openalex_orcids():
    researchers = await get_orcid_sample()
    return _researcher_collection(researchers)


@router.get("/orcid/randomized-unfiltered")
async def get_randomized_unfiltered_orcids():
    researchers = await get_random_orcid_sample_unfiltered()
    return _researcher_collection(researchers)


@router.get("/id/randomized")
async def get_randomized_sample(
    sample_size: int = Query(10, ge=1, le=5000),
    seed: int = 0,
):
    try:
        researchers = await get_sample(sample_size, seed)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return _researcher_collection(researchers)


@router.get("/authors/random")
async def get_random_author():
    try:
        researchers = await get_sample(1, seed=random.randint(1, 2_147_483_647))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not researchers:
        raise HTTPException(status_code=404, detail="No random author found")
    return researchers[0]


@router.get("/id/randomized-unfiltered")
async def get_randomized_unfiltered_sample():
    researchers = await get_random_id_sample_unfiltered()
    return _researcher_collection(researchers)
