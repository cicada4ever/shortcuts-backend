from __future__ import annotations
import httpx

SIGNER_URL = "https://sign.shortcuty.app/api/v1/sign"

class SigningError(RuntimeError):
    pass

async def sign_workflow(unsigned_bytes: bytes, filename: str) -> tuple[bytes, dict]:
    # This external service receives the entire workflow. Do not include
    # passwords, API keys, private data, or sensitive personal information.
    files = {"file": (filename, unsigned_bytes, "application/octet-stream")}
    try:
        async with httpx.AsyncClient(timeout=300) as client:
            response = await client.post(
                SIGNER_URL,
                files=files,
                data={"mode": "anyone"}
            )
    except httpx.HTTPError as exc:
        raise SigningError(f"Signing service connection failed: {exc}") from exc

    if response.status_code != 200:
        detail = response.text[:1000]
        raise SigningError(f"Signing service returned HTTP {response.status_code}: {detail}")

    signed = response.content
    if not signed.startswith(b"AEA1"):
        raise SigningError("Signer response did not contain an AEA1 signed shortcut.")
    return signed, {
        "signing_service": SIGNER_URL,
        "format": "AEA1",
        "size": len(signed)
    }
