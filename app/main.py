from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from app.api.v1.route import router as route_router
from app.core.config import settings

app = FastAPI(
    title="Njia — East African Predictive Routing Engine",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.include_router(route_router, prefix="/v1")

DEMO_PAGE = Path(__file__).resolve().parent.parent / "demo" / "index.html"


@app.get("/demo", include_in_schema=False)
async def demo():
    """Map page that calls POST /v1/route on this same server. It holds no API
    key: the person types one in, and it stays in that browser tab's memory."""
    return FileResponse(DEMO_PAGE, media_type="text/html")


@app.get("/health")
async def health():
    return {"status": "ok", "version": settings.APP_VERSION}
