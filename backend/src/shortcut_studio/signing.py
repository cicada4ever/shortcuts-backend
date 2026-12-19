from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import re

from js import AbortSignal, Object, Uint8Array, fetch
from pyodide.ffi import to_js

SIGNER_URL = "https://sign.shortcuty.app/api/v1/sign?response=json"
SIGNER_COMPATIBILITY_URL = "https://sign.shortcuty.app/api/v1/sign?response=json&compatibility=true"
SIGNING_TIMEOUT_MS = 90_000


class SigningError(RuntimeError):
    pass


def _hex_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe_filename(filename: str) -> str:
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", filename or "Shortcut.shortcut")
    name = name.strip(" .") or "Shortcut.shortcut"
    if not name.lower().endswith(".shortcut"):
        name += ".shortcut"
    return name[:120]


def _retry_delay(response) -> float:
    try:
        value = response.headers.get("Retry-After")
        return min(max(float(value), 1.0), 10.0) if value else 3.0
    except Exception:
        return 3.0


async def _post_unsigned(unsigned_bytes: bytes, filename: str, compatibility: bool = False):
    # Shortcuty's documented raw-upload mode avoids Python/JS Blob and FormData
    # interop entirely: the request body is the unsigned plist bytes.
    payload = Uint8Array.new(len(unsigned_bytes))
    for index, value in enumerate(unsigned_bytes):
        payload[index] = value

    url = SIGNER_COMPATIBILITY_URL if compatibility else SIGNER_URL
    # Python dicts are PyProxy objects, not native JavaScript RequestInit
    # objects. Convert recursively to plain JS objects before calling fetch.
    request_init = to_js(
        {
            "method": "POST",
            "body": payload,
            "headers": {
                "Accept": "application/json",
                "Content-Type": "application/octet-stream",
                "X-Filename": _safe_filename(filename),
                "User-Agent": "ShortcutForge/1.0.0 (+https://github.com/kipergrof/ShortcutForge)",
            },
            "signal": AbortSignal.timeout(SIGNING_TIMEOUT_MS),
        },
        dict_converter=Object.fromEntries,
    )
    return await fetch(url, request_init)


async def sign_workflow(unsigned_bytes: bytes, filename: str) -> tuple[bytes, dict]:
    """Sign an unsigned plist with Shortcuty's documented raw-byte API."""
    if not unsigned_bytes:
        raise SigningError("The generated shortcut is empty.")
    if unsigned_bytes.startswith(b"AEA1"):
        raise SigningError("The workflow is already signed; expected an unsigned plist.")

    try:
        compatibility_retry_used = False
        transient_retry_used = False

        while True:
            response = await _post_unsigned(
                unsigned_bytes, filename, compatibility=compatibility_retry_used
            )
            body = str(await response.text())

            try:
                result = json.loads(body)
            except Exception:
                content_type = str(response.headers.get("Content-Type") or "unknown")
                excerpt = body[:240].replace("\\n", " ").strip()
                challenge = response.headers.get("cf-mitigated")
                ray_id = response.headers.get("cf-ray")
                diagnostics = []
                if challenge:
                    diagnostics.append(f"cf-mitigated={challenge}")
                if ray_id:
                    diagnostics.append(f"cf-ray={ray_id}")
                suffix = f" [{', '.join(diagnostics)}]" if diagnostics else ""
                raise SigningError(
                    f"Shortcuty returned HTTP {response.status} with non-JSON "
                    f"content ({content_type}){suffix}: {excerpt or 'empty response'}"
                )

            if response.ok and result.get("success") is True:
                file_info = result.get("file") or {}
                encoded = file_info.get("content_base64")
                if not encoded:
                    raise SigningError("Shortcuty returned success but no signed file data.")

                try:
                    signed_bytes = base64.b64decode(encoded, validate=True)
                except Exception as exc:
                    raise SigningError("Shortcuty returned invalid Base64 file data.") from exc

                if file_info.get("format") != "AEA1" or not signed_bytes.startswith(b"AEA1"):
                    raise SigningError("Shortcuty response is not an AEA1 signed shortcut.")

                expected_input_hash = file_info.get("input_sha256")
                if expected_input_hash and _hex_sha256(unsigned_bytes).lower() != expected_input_hash.lower():
                    raise SigningError("Shortcuty signed a different file than the workflow we uploaded.")

                expected_signed_hash = file_info.get("signed_sha256")
                if expected_signed_hash and _hex_sha256(signed_bytes).lower() != expected_signed_hash.lower():
                    raise SigningError("Shortcuty signed-file checksum does not match.")

                return signed_bytes, {
                    "service": "https://sign.shortcuty.app",
                    "format": "AEA1",
                    "mode": file_info.get("signing_mode", "anyone"),
                    "size": len(signed_bytes),
                    "input_sha256_verified": bool(expected_input_hash),
                    "signed_sha256_verified": bool(expected_signed_hash),
                    "upload_mode": "raw-octet-stream",
                    "compatibility_mode": compatibility_retry_used,
                }

            error = result.get("error") or {}
            code = str(error.get("code") or "signing_failed")
            message = str(error.get("message") or f"HTTP {response.status}")

            # Shortcuty's documented compatibility mode is only used when the
            # signer explicitly reports an unsupported minimum client version.
            if (
                response.status == 422
                and code == "unsupported_minimum_client_version"
                and not compatibility_retry_used
                and len(unsigned_bytes) <= 1024 * 1024
            ):
                compatibility_retry_used = True
                continue

            # Respect Retry-After for one transient queue/rate-limit response.
            if (
                response.status in (429, 503)
                and code in ("signing_queue_full", "rate_limited")
                and not transient_retry_used
            ):
                transient_retry_used = True
                await asyncio.sleep(_retry_delay(response))
                continue

            raise SigningError(f"Shortcuty signing failed (HTTP {response.status}, {code}): {message}")

    except SigningError:
        raise
    except Exception as exc:
        raise SigningError(f"Shortcuty signing request failed: {type(exc).__name__}: {exc}") from exc
