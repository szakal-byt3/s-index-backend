from fastapi import APIRouter, Query

from src.services.s_index.calculator import (
    calculate_s_index_for_author,
    calculate_s_index_for_sample,
)
from src.utils.csv import construct_csv

router = APIRouter()


@router.get("/data")
async def get_s_index_data(
    # Kept small: each sampled author fans out into many OpenAlex requests, and
    # this endpoint is publicly reachable.
    sample_size: int = Query(10, ge=1, le=25),
    seed: int = 0,
    csv: bool = False,
):
    results = await calculate_s_index_for_sample(sample_size=sample_size, seed=seed)

    if csv:
        return construct_csv(results)

    return {"count": len(results), "results": results}


@router.get("/id/{openalex_id}/s-index")
async def get_s_index_for_openalex_author(openalex_id: str):
    return await calculate_s_index_for_author(openalex_id)


@router.get("/orcid/{orcid}/s-index")
async def get_s_index_for_orcid(orcid: str):
    return await calculate_s_index_for_author(orcid, use_orcid=True)