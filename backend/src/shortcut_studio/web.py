from __future__ import annotations
import base64
import os
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from .runtime import get_kv_namespace, set_worker_env, reset_worker_env
from .server import handle_rpc

OUTPUT_DIR = Path(os.getenv("SHORTCUT_OUTPUT_DIR", "generated")).resolve()

app = FastAPI(title="Shortcuts")

@app.api_route("/mcp", methods=["POST", "GET", "DELETE"])
@app.api_route("/mcp/", methods=["POST", "GET", "DELETE"])
async def mcp_endpoint(request: Request):
    if request.method != "POST":
        return Response(status_code=405, headers={"Allow": "POST"})
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"jsonrpc": "2.0", "id": None,
                             "error": {"code": -32700, "message": "Parse error"}}, status_code=400)
    if isinstance(body, list):
        replies = [r for r in [await handle_rpc(m) for m in body if isinstance(m, dict)] if r]
        return JSONResponse(replies) if replies else Response(status_code=202)
    reply = await handle_rpc(body) if isinstance(body, dict) else None
    return JSONResponse(reply) if reply else Response(status_code=202)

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
