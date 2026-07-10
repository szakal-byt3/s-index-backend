from fastapi import APIRouter

router = APIRouter()

@router.get("/")
async def root():
    return {"message": "S-Index API is running"}