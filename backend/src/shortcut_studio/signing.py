from __future__ import annotations

import asyncio
import base64
import hashlib
import json

from js import AbortSignal, Array, Blob, FormData, Uint8Array, fetch

SIGNER_URL = "https://sign.shortcuty.app/api/v1/sign?response=json"
SIGNING_TIMEOUT_MS = 90_000


class SigningError(RuntimeError):
    pass


def _hex_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


async def sign_workflow(unsigned_bytes: bytes, filename: str) -> tuple[bytes, dict]:
    """Sign an unsigned plist with Shortcuty's public JSON API and verify its hashes."""
    if not unsigned_bytes:
        raise SigningError("The generated shortcut is empty.")
    if unsigned_bytes.startswith(b"AEA1"):
        raise SigningError("The workflow is already signed; expected an unsigned plist.")

    try:
        payload = Uint8Array.new(len(unsigned_bytes))
        for index, value in enumerate(unsigned_bytes):
            payload[index] = value

        # Pyodide must receive a real JavaScript Array for Blob's parts argument.
        # A Python list is exposed as a Python proxy, which makes Blob throw
        # "constructor parameter 1 is not of type 'Array'".
        blob_parts = Array.new()
        blob_parts.push(payload)
        file_blob = Blob.new(blob_parts, {"type": "application/octet-stream"})
        form = FormData.new()
        form.append("file", file_blob, filename)

        for attempt in range(2):
            response = await fetch(
                SIGNER_URL,
                {
                    "method": "POST",
                    "body": form,
                    "headers": {
                        "Accept": "application/json",
                        "User-Agent": "Shortcuts-Cloud-Backend/0.4.0",
                    },
                    "signal": AbortSignal.timeout(SIGNING_TIMEOUT_MS),
                },
            )
            body = str(await response.text())

            try:
                result = json.loads(body)
            except Exception as exc:
                raise SigningError("Shortcuty returned an unreadable response.") from exc

            if response.status == 503 and result.get("error", {}).get("code") == "signing_queue_full" and attempt == 0:
                await asyncio.sleep(3)
                continue

            if not response.ok or not result.get("success"):
                error = result.get("error") or {}
                code = error.get("code", "signing_failed")
                message = error.get("message")
                raise SigningError(
                    f"Shortcuty signing failed ({code}): {message or 'HTTP ' + str(response.status)}"
                )

            file_info = result.get("file") or {}
            encoded = file_info.get("content_base64")
            if not encoded:
                raise SigningError("Shortcuty did not return signed file data.")

            try:
                signed_bytes = base64.b64decode(encoded, validate=True)
            except Exception as exc:
                raise SigningError("Shortcuty returned invalid Base64 file data.") from exc

            if not signed_bytes.startswith(b"AEA1"):
                raise SigningError("Shortcuty response is not an AEA1 signed shortcut.")

            expected_input_hash = file_info.get("input_sha256")
            if expected_input_hash and _hex_sha256(unsigned_bytes).lower() != expected_input_hash.lower():
                raise SigningError("Shortcuty signed a different file than the workflow we uploaded.")

            expected_signed_hash = file_info.get("signed_sha256")
            if expected_signed_hash and _hex_sha256(signed_bytes).lower() != expected_signed_hash.lower():
                raise SigningError("Shortcuty signed file checksum does not match.")

            return signed_bytes, {
                "service": "https://sign.shortcuty.app",
                "format": "AEA1",
                "mode": "anyone",
                "size": len(signed_bytes),
                "input_sha256_verified": bool(expected_input_hash),
                "signed_sha256_verified": bool(expected_signed_hash),
            }

        raise SigningError("Shortcuty signing queue is full. Try again shortly.")
    except SigningError:
        raise
    except Exception as exc:
        raise SigningError(f"Shortcuty signing request failed: {exc}") from exc
