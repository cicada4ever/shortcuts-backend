from __future__ import annotations
import plistlib
import uuid
from typing import Any
from .registry import inspect_action

class WorkflowError(ValueError):
    pass

_CONTROL_FLOW = {
    "is.workflow.actions.conditional",
    "is.workflow.actions.repeat.count",
    "is.workflow.actions.repeat.each",
    "is.workflow.actions.choosefrommenu",
}

def _validate_parameters(action: dict[str, Any], index: int) -> None:
    identifier = action.get("identifier")
    spec = inspect_action(identifier or "")
    if not spec:
        raise WorkflowError(
            f"Action {index + 1}: '{identifier}' is not in the action catalog."
        )
    if identifier in _CONTROL_FLOW:
        raise WorkflowError(
            f"Action {index + 1}: '{identifier}' needs structured control-flow "
            "serialization and cannot be emitted as a flat action."
        )
    params = action.get("parameters", {})
    if not isinstance(params, dict):
        raise WorkflowError(f"Action {index + 1}: parameters must be an object.")
    if not spec.get("schema_verified", False):
        # Best effort: the identifier is known but its parameters are not verified,
        # so they are passed through unchecked (reported as warnings by the service).
        return
    for key, rule in spec.get("parameters", {}).items():
        if rule.get("required") and key not in params:
            raise WorkflowError(f"Action {index + 1} ({spec['name']}): missing '{key}'.")
        if key in params and "values" in rule and params[key] not in rule["values"]:
            raise WorkflowError(
                f"Action {index + 1} ({spec['name']}): '{key}' must be one of {rule['values']}."
            )
    unknown = set(params) - set(spec.get("parameters", {}))
    if unknown:
        raise WorkflowError(
            f"Action {index + 1} ({spec['name']}): unrecognized parameters: {sorted(unknown)}"
        )

def unverified_warnings(actions: list[dict]) -> list[str]:
    out = []
    for i, a in enumerate(actions):
        spec = inspect_action(a.get("identifier", "") if isinstance(a, dict) else "")
        if spec and not spec.get("schema_verified", False):
            out.append(f"Action {i + 1} ({spec.get('name')}): parameters are unverified and were passed through as given.")
    return out

def compile_workflow(name: str, actions: list[dict], minimum_os: str = "17.0") -> dict:
    if not isinstance(name, str) or not name.strip():
        raise WorkflowError("Shortcut name cannot be empty.")
    if not isinstance(actions, list) or not actions:
        raise WorkflowError("Provide at least one action.")
    if not isinstance(minimum_os, str) or not minimum_os.strip():
        raise WorkflowError("minimum_os must be a non-empty version string.")
    built = []
    for index, item in enumerate(actions):
        if not isinstance(item, dict):
            raise WorkflowError(f"Action {index + 1} must be an object.")
        _validate_parameters(item, index)
        built.append({
            "WFWorkflowActionIdentifier": item["identifier"],
            "WFWorkflowActionParameters": item.get("parameters", {}),
            "UUID": str(uuid.uuid4()).upper()
        })
    return {
        "WFWorkflowActions": built,
        "WFWorkflowClientVersion": "5037.0.17",
        "WFWorkflowMinimumClientVersion": 900,
        "WFWorkflowMinimumClientVersionString": "900",
        "WFWorkflowName": name.strip(),
        "WFWorkflowIcon": {
            "WFWorkflowIconGlyphNumber": 61440,
            "WFWorkflowIconStartColor": 4282601983
        },
        "WFWorkflowTypes": [],
        "WFQuickActionSurfaces": [],
        "WFWorkflowInputContentItemClasses": [],
        "WFWorkflowOutputContentItemClasses": [],
        "WFWorkflowHasOutputFallback": False,
        "WFWorkflowHasShortcutInputVariables": False
    }

def serialize_workflow(workflow: dict) -> bytes:
    return plistlib.dumps(workflow, fmt=plistlib.FMT_BINARY, sort_keys=False)
