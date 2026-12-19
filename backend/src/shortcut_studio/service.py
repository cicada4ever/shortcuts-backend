from __future__ import annotations
import base64
import os
import secrets
from pathlib import Path
from .compiler import WorkflowError, compile_workflow_with_warnings, serialize_workflow
from .runtime import get_worker_env, get_kv_namespace
from .signing import sign_workflow, SigningError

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
    """Compile, remotely sign, and store a ready-to-import .shortcut file."""
    workflow, warnings = compile_workflow_with_warnings(name, actions, minimum_os)
    unsigned = serialize_workflow(workflow)
    if not unsigned:
        raise WorkflowError("The shortcut compiler returned an empty workflow.")

    # Signing is server-side. Only the unsigned workflow is sent to Shortcuty;
    # the signed result is stored in our Cloudflare KV namespace.
    signed, signing_info = await sign_workflow(unsigned, f"{name}.shortcut")
    token = secrets.token_urlsafe(18)
    filename = f"{token}.shortcut"

    kv = get_kv_namespace()
    if kv is not None:
        encoded = base64.b64encode(signed).decode("ascii")
        try:
            from js import Object
            from pyodide.ffi import to_js
            await kv.put(
                filename,
                encoded,
                to_js({"expirationTtl": 604800}, dict_converter=Object.fromEntries),
            )
        except Exception:
            await kv.put(filename, encoded)
    elif _setting("SHORTCUTS_STORAGE", "filesystem") == "kv":
        raise RuntimeError("Cloudflare KV binding SHORTCUTS_FILES is missing.")
    else:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        (OUTPUT_DIR / filename).write_bytes(signed)

    public_base_url = _setting("PUBLIC_BASE_URL")
    result = {
        "status": "signed_file_created",
        "name": name,
        "action_count": len(workflow["WFWorkflowActions"]),
        "filename": filename,
        "format": "AEA1 signed Apple Shortcut",
        "signing": {
            "status": "signed",
            **signing_info,
        },
        "privacy_notice": (
            "The unsigned workflow is sent to Shortcuty to be signed. "
            "Do not include passwords, API keys, or sensitive personal data."
        ),
        "catalog_note": "Only actions in the local catalog are accepted.",
    }
    if warnings:
        result["warnings"] = warnings
        result["warning_note"] = (
            "Mention these warnings to the user and ask them to check those actions after importing."
        )
    result["download_url"] = (
        f"{public_base_url}/downloads/{filename}" if public_base_url else None
    )
    if not public_base_url:
        result["download_note"] = (
            "Set the PUBLIC_BASE_URL Worker variable to the deployed HTTPS origin."
        )
    return result
