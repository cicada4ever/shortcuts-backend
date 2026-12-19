from __future__ import annotations
import json
from .registry import search_actions as find_actions, inspect_action as get_action
from .compiler import WorkflowError
from .service import create_shortcut
from .signing import SigningError

SERVER_INFO = {"name": "Shortcuts", "version": "0.4.0"}
SUPPORTED_PROTOCOLS = ["2026-07-28", "2025-11-25", "2025-03-26"]
DEFAULT_PROTOCOL = "2025-11-25"

TOOLS = [
    {
        "name": "search_shortcuts_actions",
        "description": "Search Apple Shortcuts built-in actions by name, identifier or parameter label (all words must match). Returns identifiers, parameter keys, enum value hints and platforms.",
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
        "description": (
            "Generate a ready-to-import, AEA1-signed .shortcut file. The cloud backend compiles the workflow, sends the unsigned workflow to the configured signing provider, validates the signed result, and stores it for download. The signing provider receives the shortcut contents; warn users not to include passwords, API keys, private tokens, or sensitive personal data. actions_json is a JSON array. "
            "Plain action: {\"identifier\": \"is.workflow.actions.getbatterylevel\", \"id\": \"bat\", "
            "\"parameters\": {\"Subject\": \"Battery Level\"}} - look up identifiers and parameter keys with "
            "search_shortcuts_actions / inspect_shortcuts_action first. \"id\" is an optional alias so later actions can use "
            "its output. In text values write {{bat}} for an action output, {{var:Name}} for a named variable, "
            "{{special:Clipboard}} (also ExtensionInput, CurrentDate, Ask, DeviceDetails, CurrentApp). A whole value can also be "
            "{\"ref\": \"bat\"}, {\"var\": \"Name\"} or {\"special\": \"Clipboard\"}. Blocks: "
            "{\"type\": \"if\", \"input\": {\"ref\": \"bat\"}, \"condition\": \"<\"|\">\"|\"is\"|\"is not\"|\"contains\"|"
            "\"does not contain\"|\"begins with\"|\"ends with\"|\"has value\"|\"no value\", \"value\": \"20\", "
            "\"then\": [...], \"else\": [...]}; {\"type\": \"repeat\", \"count\": 3, \"body\": [...]}; "
            "{\"type\": \"for_each\", \"input\": {\"ref\": \"list\"}, \"body\": [...]} (use {{var:Repeat Item}} inside); "
            "{\"type\": \"menu\", \"prompt\": \"Pick\", \"options\": {\"A\": [...], \"B\": [...]}}. "
            "Returns a signed .shortcut download link and any compiler warnings to pass on to the user. Do not describe the result as unsigned."
        ),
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
        res = find_actions(
            args.get("query") or "", args.get("platform") or "iOS", args.get("category") or "",
            int(args.get("limit") or 25), int(args.get("offset") or 0))
        res["results"] = [
            {"name": a["name"], "identifier": a["identifier"], "category": a.get("category"),
             "platforms": a.get("platforms"), "parameter_keys": list(a.get("parameters", {}))}
            for a in res["results"]]
        res["note"] = "Call inspect_shortcuts_action for parameter labels, types and allowed values."
        return json.dumps(res, ensure_ascii=False)
    if name == "inspect_shortcuts_action":
        return json.dumps(get_action(args.get("identifier") or "") or {
            "error": "Action identifier is not in the local catalog."}, ensure_ascii=False, indent=2)
    if name == "generate_apple_shortcut":
        try:
            raw = args["actions_json"]
            actions = json.loads(raw) if isinstance(raw, str) else raw
            if not isinstance(actions, list):
                raise WorkflowError("actions_json must decode to a JSON array.")
            result = await create_shortcut(args["name"], actions, args.get("minimum_os") or "17.0")
            return json.dumps(result, ensure_ascii=False, indent=2)
        except SigningError as exc:
            return json.dumps({
                "status": "error",
                "stage": "signing",
                "message": str(exc),
            }, ensure_ascii=False, indent=2)
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            return json.dumps({
                "status": "error",
                "stage": "validation",
                "message": str(exc),
            }, ensure_ascii=False, indent=2)
    raise KeyError(name)

async def handle_rpc(msg: dict):
    """Handle one JSON-RPC message. Returns a response dict, or None for notifications."""
    method, mid, params = msg.get("method"), msg.get("id"), msg.get("params") or {}
    if mid is None:
        return None
    def ok(result): return {"jsonrpc": "2.0", "id": mid, "result": result}
    def err(code, text): return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": text}}
    if method == "server/discover":
        return ok({
            "resultType": "complete",
            "supportedVersions": SUPPORTED_PROTOCOLS,
            "_meta": {
                "io.modelcontextprotocol/serverInfo": SERVER_INFO,
            },
            "capabilities": {
                "tools": {"listChanged": False},
            },
        })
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
