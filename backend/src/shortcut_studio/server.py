from __future__ import annotations
import json
from .registry import search_actions as find_actions, inspect_action as get_action
from .compiler import WorkflowError
from .service import create_shortcut

SERVER_INFO = {"name": "Shortcuts", "version": "0.3.1"}
DEFAULT_PROTOCOL = "2025-03-26"

TOOLS = [
    {
        "name": "search_shortcuts_actions",
        "description": "Search the Apple Shortcuts identifier catalog. Results include schema confidence and platform availability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "default": ""},
                "platform": {"type": "string", "default": "iOS"},
                "category": {"type": "string", "default": ""},
                "limit": {"type": "integer", "default": 25},
                "offset": {"type": "integer", "default": 0},
            },
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False, "destructiveHint": False},
    },
    {
        "name": "inspect_shortcuts_action",
        "description": "Inspect an action identifier, parameter schema, evidence, and support confidence.",
        "inputSchema": {
            "type": "object",
            "properties": {"identifier": {"type": "string"}},
            "required": ["identifier"],
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False, "destructiveHint": False},
    },
    {
        "name": "generate_apple_shortcut",
        "description": "Compile an unsigned .shortcut workflow for the user to sign locally on iPhone. No remote signing is performed.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "actions_json": {"type": "string"},
                "minimum_os": {"type": "string", "default": "17.0"},
            },
            "required": ["name", "actions_json"],
        },
        "annotations": {"readOnlyHint": False, "openWorldHint": False, "destructiveHint": False},
    },
]

async def call_tool(name: str, args: dict) -> str:
    if name == "search_shortcuts_actions":
        return json.dumps(find_actions(
            args.get("query", ""), args.get("platform", "iOS"), args.get("category", ""),
            int(args.get("limit", 25)), int(args.get("offset", 0))), ensure_ascii=False, indent=2)
    if name == "inspect_shortcuts_action":
        return json.dumps(get_action(args.get("identifier", "")) or {
            "error": "Action identifier is not in the local catalog."}, ensure_ascii=False, indent=2)
    if name == "generate_apple_shortcut":
        try:
            actions = json.loads(args["actions_json"])
            if not isinstance(actions, list):
                raise WorkflowError("actions_json must decode to a JSON array.")
            result = await create_shortcut(args["name"], actions, args.get("minimum_os", "17.0"))
            return json.dumps(result, ensure_ascii=False, indent=2)
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            return json.dumps({"status": "error", "message": str(exc)}, ensure_ascii=False, indent=2)
    raise KeyError(name)

async def handle_rpc(msg: dict):
    """Handle one JSON-RPC message. Returns a response dict, or None for notifications."""
    method, mid, params = msg.get("method"), msg.get("id"), msg.get("params") or {}
    if mid is None:
        return None
    def ok(result): return {"jsonrpc": "2.0", "id": mid, "result": result}
    def err(code, text): return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": text}}
    if method == "initialize":
        return ok({"protocolVersion": params.get("protocolVersion") or DEFAULT_PROTOCOL,
                   "capabilities": {"tools": {"listChanged": False}}, "serverInfo": SERVER_INFO})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        try:
            text = await call_tool(params.get("name", ""), params.get("arguments") or {})
            return ok({"content": [{"type": "text", "text": text}], "isError": False})
        except KeyError:
            return err(-32602, f"Unknown tool: {params.get('name')}")
        except Exception as exc:
            return ok({"content": [{"type": "text", "text": f"Tool error: {exc}"}], "isError": True})
    return err(-32601, f"Method not found: {method}")
