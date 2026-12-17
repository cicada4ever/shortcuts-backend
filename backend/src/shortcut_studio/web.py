from __future__ import annotations
import os
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from mcp.server.fastmcp import FastMCP
from .server import mcp

OUTPUT_DIR = Path(os.getenv("SHORTCUT_OUTPUT_DIR", "generated")).resolve()
app = FastAPI(title="Shortcut Studio")
app.mount("/mcp", mcp.streamable_http_app())

@app.get("/health")
def health():
    return {"status": "ok", "service": "shortcut-studio"}

@app.get("/downloads/{filename}")
def download(filename: str):
    # Opaque generated filenames only; prevent path traversal.
    if Path(filename).name != filename or not filename.endswith(".shortcut"):
        raise HTTPException(status_code=404, detail="Not found")
    path = OUTPUT_DIR / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File expired or not found")
    return FileResponse(
        path, media_type="application/octet-stream",
        filename=filename, headers={"Cache-Control": "no-store"}
    )

@app.get("/")
def root():
    return JSONResponse({
        "name": "Shortcut Studio",
        "mcp_endpoint": "/mcp",
        "health": "/health",
        "note": "Set PUBLIC_BASE_URL to this server's HTTPS origin."
    })
