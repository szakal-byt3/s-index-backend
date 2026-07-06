from fastapi import APIRouter, Query

from src.services.s_index.calculator import calculate_s_index_for_sample

router = APIRouter()

@router.get("/data")
async def get_s_index_data(sample_size: int = Query(10, ge=1, le=200)):
    return await calculate_s_index_for_sample(sample_size)