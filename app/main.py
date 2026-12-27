from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse

from app.api import router
from app.mcp_server import mcp
from app.services import Rejected

mcp_app = mcp.http_app(path="/mcp")
app = FastAPI(title="Twiggy Genie", lifespan=mcp_app.lifespan)
app.include_router(router)


@app.exception_handler(Rejected)
async def rejected(_, exc: Rejected):
    return JSONResponse({"detail": str(exc)}, status_code=400)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/")
async def dashboard():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


app.mount("/", mcp_app)  # last, so it only receives /mcp
