from __future__ import annotations
import json
from mcp.server.fastmcp import FastMCP
from .registry import search_actions as find_actions, inspect_action as get_action
from .compiler import WorkflowError
from .service import create_shortcut

# In MCP Python SDK 1.x, Streamable HTTP options belong on FastMCP's
# constructor. FastMCP.streamable_http_app() takes no keyword arguments.
mcp = FastMCP(
    "Shortcuts",
    stateless_http=True,
    json_response=True,
    streamable_http_path="/",
)

@mcp.tool()
def search_shortcuts_actions(query: str = "", platform: str = "iOS", category: str = "", limit: int = 25, offset: int = 0) -> str:
    """Search the Apple Shortcuts identifier catalog. Results include schema confidence and platform availability."""
    return json.dumps(find_actions(query, platform, category, limit, offset), ensure_ascii=False, indent=2)

@mcp.tool()
def inspect_shortcuts_action(identifier: str) -> str:
    """Inspect an action identifier, parameter schema, evidence, and support confidence."""
    return json.dumps(get_action(identifier) or {
        "error": "Action identifier is not in the local catalog."
    }, ensure_ascii=False, indent=2)

@mcp.tool()
async def generate_apple_shortcut(name: str, actions_json: str, minimum_os: str = "17.0") -> str:
    """Compile an unsigned .shortcut workflow for the user to sign locally on iPhone. No remote signing is performed."""
    try:
        actions = json.loads(actions_json)
        if not isinstance(actions, list):
            raise WorkflowError("actions_json must decode to a JSON array.")
        result = await create_shortcut(name, actions, minimum_os)
        return json.dumps(result, ensure_ascii=False, indent=2)
    except (ValueError, json.JSONDecodeError) as exc:
        return json.dumps({"status": "error", "message": str(exc)}, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    mcp.run()
