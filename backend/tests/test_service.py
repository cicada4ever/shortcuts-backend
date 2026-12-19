import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from shortcut_studio import service


class SignedServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_stores_signed_shortcut_and_returns_download_url(self):
        signed = b"AEA1signed-shortcut"
        with tempfile.TemporaryDirectory() as tmp:
            with (
                patch.object(service, "OUTPUT_DIR", Path(tmp)),
                patch.object(
                    service,
                    "compile_workflow_with_warnings",
                    return_value=({"WFWorkflowActions": [{"id": "a"}]}, []),
                ),
                patch.object(service, "serialize_workflow", return_value=b"bplist00unsigned"),
                patch.object(
                    service,
                    "sign_workflow",
                    new=AsyncMock(return_value=(signed, {
                        "service": "https://sign.shortcuty.app/api/v1/sign",
                        "format": "AEA1",
                        "mode": "anyone",
                        "size": len(signed),
                    })),
                ),
                patch.object(service, "get_kv_namespace", return_value=None),
                patch.object(service, "_setting", side_effect=lambda key, default="": (
                    "https://example.test" if key == "PUBLIC_BASE_URL" else default
                )),
            ):
                result = await service.create_shortcut("Demo", [{"identifier": "example"}])

            self.assertEqual(result["status"], "signed_file_created")
            self.assertEqual(result["format"], "AEA1 signed Apple Shortcut")
            self.assertTrue(result["download_url"].startswith("https://example.test/downloads/"))
            self.assertEqual((Path(tmp) / result["filename"]).read_bytes(), signed)

    async def test_stores_signed_bytes_in_cloudflare_kv(self):
        signed = b"AEA1signed-shortcut"

        class FakeKV:
            def __init__(self):
                self.values = {}

            async def put(self, key, value, options=None):
                self.values[key] = value

        kv = FakeKV()
        with (
            patch.object(
                service,
                "compile_workflow_with_warnings",
                return_value=({"WFWorkflowActions": []}, []),
            ),
            patch.object(service, "serialize_workflow", return_value=b"bplist00unsigned"),
            patch.object(service, "sign_workflow", new=AsyncMock(return_value=(signed, {
                "service": "https://sign.shortcuty.app/api/v1/sign",
                "format": "AEA1",
                "mode": "anyone",
                "size": len(signed),
            }))),
            patch.object(service, "get_kv_namespace", return_value=kv),
            patch.object(service, "_setting", side_effect=lambda key, default="": (
                "https://example.test" if key == "PUBLIC_BASE_URL" else default
            )),
        ):
            result = await service.create_shortcut("Demo", [])

        self.assertEqual(base64.b64decode(kv.values[result["filename"]]), signed)
        self.assertEqual(result["status"], "signed_file_created")


if __name__ == "__main__":
    unittest.main()
