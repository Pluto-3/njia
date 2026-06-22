from fastapi import FastAPI
from app.api.v1.route import router as route_router
from app.core.config import settings

app = FastAPI(
    title="Njia — East African Predictive Routing Engine",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.include_router(route_router, prefix="/v1")


@app.get("/health")
async def health():
    return {"status": "ok", "version": settings.APP_VERSION}
