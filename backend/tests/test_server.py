import unittest

from shortcut_studio.server import handle_rpc, SUPPORTED_PROTOCOLS


class MCPDiscoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_server_discover_advertises_supported_versions_and_tools(self):
        request = {
            "jsonrpc": "2.0",
            "id": 7,
            "method": "server/discover",
            "params": {
                "_meta": {
                    "io.modelcontextprotocol/protocolVersion": "2026-07-28",
                    "io.modelcontextprotocol/clientCapabilities": {},
                }
            },
        }
        response = await handle_rpc(request)
        result = response["result"]

        self.assertEqual(result["resultType"], "complete")
        self.assertEqual(result["supportedVersions"], SUPPORTED_PROTOCOLS)
        self.assertEqual(
            result["_meta"]["io.modelcontextprotocol/serverInfo"]["name"],
            "Shortcuts",
        )
        self.assertIn("tools", result["capabilities"])


if __name__ == "__main__":
    unittest.main()
