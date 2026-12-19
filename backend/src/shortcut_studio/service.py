from __future__ import annotations
import base64
import os
import secrets
from pathlib import Path
from .compiler import compile_workflow_with_warnings, serialize_workflow
from .runtime import get_worker_env, get_kv_namespace

OUTPUT_DIR = Path(os.getenv("SHORTCUT_OUTPUT_DIR", "generated")).resolve()

def _setting(name: str, default: str = "") -> str:
    env = get_worker_env()
    if env is not None:
        value = getattr(env, name, None)
        if value is not None:
            return str(value).rstrip("/") if name == "PUBLIC_BASE_URL" else str(value)
    value = os.getenv(name, default)
    return value.rstrip("/") if name == "PUBLIC_BASE_URL" else value

async def create_shortcut(name: str, actions: list[dict], minimum_os: str = "17.0") -> dict:
    """Create an unsigned .shortcut payload; signing is always performed locally by the user."""
    workflow, warnings = compile_workflow_with_warnings(name, actions, minimum_os)
    unsigned = serialize_workflow(workflow)
    token = secrets.token_urlsafe(18)
    filename = f"{token}.shortcut"

    kv = get_kv_namespace()
    if kv is not None:
        # Store base64 text to keep the KV value portable across Python/JS FFI.
        encoded = base64.b64encode(unsigned).decode("ascii")
        try:  # keep files for 7 days; fall back to no expiry if the option is rejected
            from js import Object
            from pyodide.ffi import to_js
            await kv.put(filename, encoded, to_js({"expirationTtl": 604800}, dict_converter=Object.fromEntries))
        except Exception:
            await kv.put(filename, encoded)
    elif _setting("SHORTCUTS_STORAGE", "filesystem") == "kv":
        raise RuntimeError("Cloudflare KV binding SHORTCUTS_FILES is missing.")
    else:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        (OUTPUT_DIR / filename).write_bytes(unsigned)

    public_base_url = _setting("PUBLIC_BASE_URL")
    result = {
        "status": "unsigned_file_created",
        "name": name,
        "action_count": len(workflow["WFWorkflowActions"]),
        "filename": filename,
        "format": "unsigned binary plist workflow (.shortcut)",
        "signing": "not_performed; user signs locally on iPhone",
        "privacy": "workflow bytes are not sent to a third-party signing service",
        "catalog_note": "Only actions in the local catalog are accepted."
    }
    if warnings:
        result["warnings"] = warnings
        result["warning_note"] = "Mention these warnings to the user and ask them to check those actions after importing."
    if public_base_url:
        result["download_url"] = f"{public_base_url}/downloads/{filename}"
    else:
        result["download_url"] = None
        result["download_note"] = "Set the PUBLIC_BASE_URL Worker variable to the deployed HTTPS origin."
    return result
