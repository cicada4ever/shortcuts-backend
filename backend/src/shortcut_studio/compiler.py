"""Compile a friendly JSON workflow description into an (unsigned) .shortcut plist.

Supported on top of plain actions:
  * ``id``      - alias on an action so later actions can use its output
  * values      - "text {{alias}} {{var:Name}} {{special:Clipboard}}", {"ref": "alias"},
                  {"var": "Name"}, {"special": "ExtensionInput"}
  * blocks      - {"type": "if" | "repeat" | "for_each" | "menu", ...}
"""
from __future__ import annotations

import plistlib
import re
import uuid
from typing import Any

from .registry import inspect_action

PLACEHOLDER = "\ufffc"
TOKEN = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")
SPECIALS = {"ExtensionInput", "Clipboard", "CurrentDate", "Ask", "DeviceDetails", "CurrentApp"}

CONDITIONS = {
    "<": (0, "num"), "less than": (0, "num"), "is less than": (0, "num"),
    "<=": (1, "num"), "is less than or equal to": (1, "num"),
    ">": (2, "num"), "greater than": (2, "num"), "is greater than": (2, "num"),
    ">=": (3, "num"), "is greater than or equal to": (3, "num"),
    "is": (4, "str"), "equals": (4, "str"), "==": (4, "str"), "=": (4, "str"),
    "is not": (5, "str"), "not equals": (5, "str"), "!=": (5, "str"),
    "begins with": (8, "str"), "ends with": (9, "str"),
    "contains": (99, "str"), "does not contain": (999, "str"),
    "has any value": (100, None), "has value": (100, None),
    "does not have any value": (101, None), "no value": (101, None),
}


class WorkflowError(ValueError):
    pass


def _uid() -> str:
    return str(uuid.uuid4()).upper()


class _Builder:
    def __init__(self) -> None:
        self.out: list[dict] = []
        self.aliases: dict[str, tuple[str, str]] = {}
        self.warnings: list[str] = []
        self.count = 0  # top-level + nested actions, for error messages

    # ---------- values ----------
    def _token(self, spec: str, where: str) -> dict:
        spec = spec.strip()
        if spec.startswith("var:"):
            return {"Type": "Variable", "VariableName": spec[4:].strip()}
        if spec.startswith("special:"):
            name = spec[8:].strip()
            if name not in SPECIALS:
                raise WorkflowError(f"{where}: unknown special value '{name}'. Use one of {sorted(SPECIALS)}.")
            return {"Type": name}
        if spec in self.aliases:
            u, n = self.aliases[spec]
            return {"Type": "ActionOutput", "OutputUUID": u, "OutputName": n}
        raise WorkflowError(
            f"{where}: '{spec}' is not defined yet. Give an earlier action an \"id\" of '{spec}', "
            "or use {{var:Name}} / {{special:Clipboard}}."
        )

    def _string(self, text: str, where: str) -> Any:
        if "{{" not in text:
            return text
        parts, atts, last = [], {}, 0
        for m in TOKEN.finditer(text):
            parts.append(text[last:m.start()])
            pos = sum(len(p) for p in parts)
            atts[f"{{{pos}, 1}}"] = self._token(m.group(1), where)
            parts.append(PLACEHOLDER)
            last = m.end()
        parts.append(text[last:])
        return {"Value": {"string": "".join(parts), "attachmentsByRange": atts},
                "WFSerializationType": "WFTextTokenString"}

    def _attachment(self, token: dict, as_text: bool) -> dict:
        if as_text:
            return {"Value": {"string": PLACEHOLDER, "attachmentsByRange": {"{0, 1}": token}},
                    "WFSerializationType": "WFTextTokenString"}
        return {"Value": token, "WFSerializationType": "WFTextTokenAttachment"}

    def _value(self, v: Any, key: str, spec: dict | None, where: str) -> Any:
        is_text = bool(spec and spec.get("parameters", {}).get(key, {}).get("type") == "text")
        if isinstance(v, str):
            return self._string(v, where)
        if isinstance(v, dict) and len(v) == 1:
            (k, val), = v.items()
            if k == "ref":
                return self._attachment(self._token(str(val), where), is_text)
            if k == "var":
                return self._attachment({"Type": "Variable", "VariableName": str(val)}, is_text)
            if k == "special":
                return self._attachment(self._token(f"special:{val}", where), is_text)
        return v  # numbers, booleans, lists and raw plist dicts pass through unchanged

    def _input_ref(self, v: Any, where: str) -> dict:
        """WFInput for If / Repeat with Each: must be a reference."""
        if isinstance(v, str) and TOKEN.fullmatch(v.strip()):
            v = {"token": TOKEN.fullmatch(v.strip()).group(1)}
        if isinstance(v, dict) and len(v) == 1:
            (k, val), = v.items()
            if k == "ref":
                tok = self._token(str(val), where)
            elif k == "var":
                tok = {"Type": "Variable", "VariableName": str(val)}
            elif k == "special":
                tok = self._token(f"special:{val}", where)
            elif k == "token":
                tok = self._token(str(val), where)
            else:
                tok = None
            if tok:
                return {"Type": "Variable",
                        "Variable": {"Value": tok, "WFSerializationType": "WFTextTokenAttachment"}}
        raise WorkflowError(f"{where}: 'input' must be a reference like {{\"ref\": \"alias\"}} or {{\"var\": \"Name\"}}.")

    # ---------- emitting ----------
    def _emit(self, identifier: str, params: dict) -> str:
        u = params.setdefault("UUID", _uid())
        self.out.append({"WFWorkflowActionIdentifier": identifier, "WFWorkflowActionParameters": params})
        return u

    def _plain(self, item: dict, where: str) -> None:
        identifier = item.get("identifier")
        spec = inspect_action(identifier or "")
        if not spec:
            raise WorkflowError(f"{where}: '{identifier}' is not in the action catalog.")
        if spec.get("status") == "structured_block":
            raise WorkflowError(f"{where}: {spec['name']} must be written as a block ({spec['evidence']})")
        raw = item.get("parameters", {})
        if not isinstance(raw, dict):
            raise WorkflowError(f"{where}: parameters must be an object.")
        known = spec.get("parameters", {})
        params: dict[str, Any] = {}
        for key, val in raw.items():
            if known and key not in known and key not in ("CustomOutputName", "UUID"):
                self.warnings.append(f"{where} ({spec['name']}): '{key}' is not a known parameter; passed through.")
            params[key] = self._value(val, key, spec, where)
        alias = item.get("id")
        if alias:
            if alias in self.aliases:
                raise WorkflowError(f"{where}: id '{alias}' is used twice.")
        u = self._emit(identifier, params)
        if alias:
            self.aliases[alias] = (u, params.get("CustomOutputName") or spec["name"])
        if spec.get("platforms") and "iOS" not in spec["platforms"]:
            self.warnings.append(f"{where} ({spec['name']}): only available on macOS.")

    def _block_list(self, items: Any, where: str) -> None:
        if items is None:
            return
        if not isinstance(items, list):
            raise WorkflowError(f"{where}: expected a list of actions.")
        for i, item in enumerate(items):
            self.action(item, f"{where}.{i + 1}")

    def action(self, item: Any, where: str) -> None:
        if not isinstance(item, dict):
            raise WorkflowError(f"{where} must be an object.")
        kind = item.get("type")
        if kind is None:
            return self._plain(item, where)
        g = _uid()
        if kind == "if":
            cond = str(item.get("condition", "is")).strip().lower()
            if cond not in CONDITIONS:
                raise WorkflowError(f"{where}: unknown condition '{cond}'. Use one of {sorted(CONDITIONS)}.")
            code, lit = CONDITIONS[cond]
            p = {"GroupingIdentifier": g, "WFControlFlowMode": 0, "WFCondition": code,
                 "WFInput": self._input_ref(item.get("input"), where)}
            if lit == "str":
                p["WFConditionalActionString"] = self._string(str(item.get("value", "")), where)
            elif lit == "num":
                p["WFNumberValue"] = str(item.get("value", "0"))
            self._emit("is.workflow.actions.conditional", p)
            self._block_list(item.get("then"), where + ".then")
            if item.get("else"):
                self._emit("is.workflow.actions.conditional", {"GroupingIdentifier": g, "WFControlFlowMode": 1})
                self._block_list(item.get("else"), where + ".else")
            self._emit("is.workflow.actions.conditional", {"GroupingIdentifier": g, "WFControlFlowMode": 2})
        elif kind == "repeat":
            count = item.get("count", 1)
            self._emit("is.workflow.actions.repeat.count",
                       {"GroupingIdentifier": g, "WFControlFlowMode": 0,
                        "WFRepeatCount": self._value(count, "WFRepeatCount", None, where)})
            self._block_list(item.get("body"), where + ".body")
            self._emit("is.workflow.actions.repeat.count", {"GroupingIdentifier": g, "WFControlFlowMode": 2})
        elif kind == "for_each":
            self._emit("is.workflow.actions.repeat.each",
                       {"GroupingIdentifier": g, "WFControlFlowMode": 0,
                        "WFInput": self._input_ref(item.get("input"), where)})
            self._block_list(item.get("body"), where + ".body")
            self._emit("is.workflow.actions.repeat.each", {"GroupingIdentifier": g, "WFControlFlowMode": 2})
        elif kind == "menu":
            options = item.get("options")
            if not isinstance(options, dict) or not options:
                raise WorkflowError(f"{where}: 'options' must be an object like {{\"Title\": [actions...]}}.")
            self._emit("is.workflow.actions.choosefrommenu",
                       {"GroupingIdentifier": g, "WFControlFlowMode": 0,
                        "WFMenuPrompt": item.get("prompt", ""), "WFMenuItems": list(options)})
            for title, body in options.items():
                self._emit("is.workflow.actions.choosefrommenu",
                           {"GroupingIdentifier": g, "WFControlFlowMode": 1, "WFMenuItemTitle": title})
                self._block_list(body, f"{where}.{title}")
            self._emit("is.workflow.actions.choosefrommenu", {"GroupingIdentifier": g, "WFControlFlowMode": 2})
        else:
            raise WorkflowError(f"{where}: unknown block type '{kind}'. Use if, repeat, for_each or menu.")


def compile_workflow_with_warnings(name: str, actions: list[dict], minimum_os: str = "17.0") -> tuple[dict, list[str]]:
    if not isinstance(name, str) or not name.strip():
        raise WorkflowError("Shortcut name cannot be empty.")
    if not isinstance(actions, list) or not actions:
        raise WorkflowError("Provide at least one action.")
    if not isinstance(minimum_os, str) or not minimum_os.strip():
        raise WorkflowError("minimum_os must be a non-empty version string.")
    b = _Builder()
    for i, item in enumerate(actions):
        b.action(item, f"Action {i + 1}")
    wf = {
        "WFWorkflowActions": b.out,
        "WFWorkflowClientVersion": "5037.0.17",
        "WFWorkflowMinimumClientVersion": 900,
        "WFWorkflowMinimumClientVersionString": "900",
        "WFWorkflowName": name.strip(),
        "WFWorkflowIcon": {"WFWorkflowIconGlyphNumber": 61440, "WFWorkflowIconStartColor": 4282601983},
        "WFWorkflowTypes": [],
        "WFQuickActionSurfaces": [],
        "WFWorkflowInputContentItemClasses": [],
        "WFWorkflowOutputContentItemClasses": [],
        "WFWorkflowHasOutputFallback": False,
        "WFWorkflowHasShortcutInputVariables": False,
    }
    return wf, b.warnings


def compile_workflow(name: str, actions: list[dict], minimum_os: str = "17.0") -> dict:
    return compile_workflow_with_warnings(name, actions, minimum_os)[0]


def serialize_workflow(workflow: dict) -> bytes:
    return plistlib.dumps(workflow, fmt=plistlib.FMT_BINARY, sort_keys=False)
