from __future__ import annotations

from js import AbortSignal, Blob, FormData, Uint8Array, fetch

SIGNER_URL = "https://sign.shortcuty.app/api/v1/sign"
SIGNING_TIMEOUT_MS = 300_000


class SigningError(RuntimeError):
    pass


async def sign_workflow(unsigned_bytes: bytes, filename: str) -> tuple[bytes, dict]:
    """Send an unsigned plist workflow to Shortcuty's documented cloud signing API."""
    if not unsigned_bytes:
        raise SigningError("The generated shortcut is empty.")
    if unsigned_bytes.startswith(b"AEA1"):
        raise SigningError("The workflow is already signed; expected an unsigned plist.")

    try:
        # Build a JavaScript Uint8Array so the Python Worker can pass the
        # exact binary plist bytes to the browser-compatible FormData API.
        payload = Uint8Array.new(len(unsigned_bytes))
        for index, value in enumerate(unsigned_bytes):
            payload[index] = value

        file_blob = Blob.new(
            [payload],
            {"type": "application/octet-stream"},
        )
        form = FormData.new()
        form.append("file", file_blob, filename)
        form.append("mode", "anyone")

        response = await fetch(
            SIGNER_URL + "?response=download",
            {
                "method": "POST",
                "body": form,
                "signal": AbortSignal.timeout(SIGNING_TIMEOUT_MS),
            },
        )

        if not response.ok:
            detail = str(await response.text())[:1200]
            raise SigningError(
                f"Signing service returned HTTP {response.status}: {detail}"
            )

        buffer = await response.arrayBuffer()
        signed_bytes = bytes(Uint8Array.new(buffer).to_py())
    except SigningError:
        raise
    except Exception as exc:
        raise SigningError(f"Signing service request failed: {exc}") from exc

    if not signed_bytes.startswith(b"AEA1"):
        raise SigningError(
            "The signing service response was not an AEA1 signed shortcut."
        )

    return signed_bytes, {
        "service": SIGNER_URL,
        "format": "AEA1",
        "mode": "anyone",
        "size": len(signed_bytes),
    }
