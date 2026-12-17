import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from shortcut_studio import service

class UnsignedServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_writes_unsigned_shortcut_without_remote_signing(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(service, "OUTPUT_DIR", Path(tmp)), patch.object(service, "compile_workflow", return_value={"WFWorkflowName": "Demo"}), patch.object(service, "serialize_workflow", return_value=b"bplist00unsigned"), patch.object(service, "PUBLIC_BASE_URL", "https://example.test"):
                result = await service.create_shortcut("Demo", [{"identifier": "example"}])
            self.assertEqual(result["status"], "unsigned_file_created")
            self.assertEqual(result["signing"], "not_performed; user signs locally on iPhone")
            self.assertTrue(result["filename"].endswith(".shortcut"))
            self.assertEqual((Path(tmp) / result["filename"]).read_bytes(), b"bplist00unsigned")
            self.assertIn("/downloads/", result["download_url"])
