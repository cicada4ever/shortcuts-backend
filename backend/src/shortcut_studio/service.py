from __future__ import annotations
import os
import secrets
from pathlib import Path
from .compiler import compile_workflow, serialize_workflow

OUTPUT_DIR = Path(os.getenv("SHORTCUT_OUTPUT_DIR", "generated")).resolve()
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")

async def create_shortcut(name: str, actions: list[dict], minimum_os: str = "17.0") -> dict:
    """Create an unsigned .shortcut payload for the user to sign on-device.

    No external signing service is contacted and no workflow bytes leave this
    process. The resulting binary plist is an unsigned workflow payload; it is
    not an AEA1-signed import file until the user signs it on their iPhone.
    """
    workflow = compile_workflow(name, actions, minimum_os)
    unsigned = serialize_workflow(workflow)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(18)
    filename = f"{token}.shortcut"
    (OUTPUT_DIR / filename).write_bytes(unsigned)
    result = {
        "status": "unsigned_file_created",
        "name": name,
        "action_count": len(actions),
        "filename": filename,
        "format": "unsigned binary plist workflow (.shortcut)",
        "signing": "not_performed; user signs locally on iPhone",
        "privacy": "workflow bytes are not sent to a third-party signing service",
        "catalog_note": "Only actions in the local evidence-gated catalog are accepted."
    }
    if PUBLIC_BASE_URL:
        result["download_url"] = f"{PUBLIC_BASE_URL}/downloads/{filename}"
    else:
        result["download_url"] = None
        result["download_note"] = "Set PUBLIC_BASE_URL after deploying the HTTPS download endpoint."
    return result
