from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse
from app.api.v1.route import router as route_router
from app.core.config import settings
from app.services.messages import INVALID_SW, INVALID_SW_OTHER

app = FastAPI(
    title="Njia — East African Predictive Routing Engine",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.include_router(route_router, prefix="/v1")


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    if isinstance(exc.body, dict) and exc.body.get("language") == "sw":
        errors = [{**e, "msg": INVALID_SW.get(e["type"], INVALID_SW_OTHER)} for e in exc.errors()]
        exc = RequestValidationError(errors, body=exc.body)
    return await request_validation_exception_handler(request, exc)


DEMO_PAGE = Path(__file__).resolve().parent.parent / "demo" / "index.html"


@app.get("/demo", include_in_schema=False)
async def demo():
    """Map page that calls POST /v1/route on this same server. It holds no API
    key: the person types one in, and it stays in that browser tab's memory."""
    if not DEMO_PAGE.is_file():
        raise HTTPException(status_code=404, detail="Demo page is not installed.")
    return FileResponse(DEMO_PAGE, media_type="text/html")


@app.get("/health")
async def health():
    return {"status": "ok", "version": settings.APP_VERSION}
