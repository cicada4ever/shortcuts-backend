from __future__ import annotations
import json
from pathlib import Path

DATA_PATH = Path(__file__).resolve().parent / "data" / "actions.json"

def load_registry() -> dict:
    try:
        from .actions_data import DATA
        return DATA
    except ImportError:
        return json.loads(DATA_PATH.read_text(encoding="utf-8"))

def search_actions(query: str = "", platform: str = "iOS", category: str = "", limit: int = 25, offset: int = 0) -> dict:
    q = query.casefold().strip()
    c = category.casefold().strip()
    found = []
    for item in load_registry().get("actions", []):
        # Empty platforms means availability is unknown, not that the action is unavailable.
        supported = item.get("platforms", [])
        if supported and platform and platform not in supported:
            continue
        if c and c not in item.get("category", "").casefold():
            continue
        haystack = " ".join([
            item.get("name", ""), item.get("identifier", ""),
            item.get("description", ""), item.get("category", ""),
            " ".join(p.get("label", "") for p in item.get("parameters", {}).values()),
        ]).casefold()
        if not q or all(word in haystack for word in q.split()):
            found.append(item)
    safe_limit = max(1, min(int(limit), 50))
    safe_offset = max(0, int(offset))
    return {
        "total": len(found),
        "offset": safe_offset,
        "limit": safe_limit,
        "has_more": safe_offset + safe_limit < len(found),
        "results": found[safe_offset:safe_offset + safe_limit],
    }

def inspect_action(identifier: str) -> dict | None:
    return next((a for a in load_registry().get("actions", [])
                 if a.get("identifier") == identifier), None)
