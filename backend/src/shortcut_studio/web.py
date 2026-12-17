from __future__ import annotations
import base64
import contextlib
import os
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from .runtime import get_kv_namespace, set_worker_env, reset_worker_env
from .server import mcp

OUTPUT_DIR = Path(os.getenv("SHORTCUT_OUTPUT_DIR", "generated")).resolve()

@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    # Mounted MCP sub-app lifespans are not run by Starlette. The parent app
    # must explicitly start the MCP session manager.
    async with mcp.session_manager.run():
        yield

app = FastAPI(title="Shortcuts", lifespan=lifespan)
# Mount at /mcp and set the inner route to "/" so the public endpoint is /mcp.
app.mount("/mcp", mcp.streamable_http_app(
    stateless_http=True,
    json_response=True,
    streamable_http_path="/"
))

class WorkerEnvironmentMiddleware:
    """Expose the request-scoped Cloudflare env binding to MCP tool calls."""
    def __init__(self, application):
        self.application = application

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.application(scope, receive, send)
            return
        token = set_worker_env(scope.get("env"))
        try:
            await self.application(scope, receive, send)
        finally:
            reset_worker_env(token)

app.add_middleware(WorkerEnvironmentMiddleware)

@app.get("/health")
def health():
    return {"status": "ok", "service": "shortcuts"}

@app.get("/downloads/{filename}")
async def download(filename: str):
    if Path(filename).name != filename or not filename.endswith(".shortcut"):
        raise HTTPException(status_code=404, detail="Not found")

    kv = get_kv_namespace()
    if kv is not None:
        encoded = await kv.get(filename)
        if encoded is None:
            raise HTTPException(status_code=404, detail="File expired or not found")
        try:
            payload = base64.b64decode(encoded, validate=True)
        except Exception as exc:
            raise HTTPException(status_code=500, detail="Stored shortcut is invalid") from exc
        return Response(
            content=payload,
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "no-store"
            }
        )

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
        "name": "Shortcuts",
        "mcp_endpoint": "/mcp",
        "health": "/health",
        "storage": "Cloudflare KV" if get_kv_namespace() is not None else "local filesystem"
    })
