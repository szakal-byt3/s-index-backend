from fastapi import APIRouter, Query

from src.services.openalex.sampling import get_sample, get_sample_unfiltered

router = APIRouter()

@router.get("/id/randomized")
async def get_randomized_sample(sample_size: int = Query(10, ge=1, le=200)):
    return await get_sample(sample_size)


@router.get("/id/randomized-unfiltered")
async def get_randomized_unfiltered_sample(sample_size: int = Query(10, ge=1, le=200)):
    return await get_sample_unfiltered(sample_size)