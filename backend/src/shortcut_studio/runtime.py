from __future__ import annotations
from contextvars import ContextVar, Token
from typing import Any

_worker_env: ContextVar[Any | None] = ContextVar("shortcuts_worker_env", default=None)

def set_worker_env(env: Any | None) -> Token:
    return _worker_env.set(env)

def reset_worker_env(token: Token) -> None:
    _worker_env.reset(token)

def get_worker_env() -> Any | None:
    return _worker_env.get()

def get_kv_namespace() -> Any | None:
    env = get_worker_env()
    if env is None:
        return None
    return getattr(env, "SHORTCUTS_FILES", None)
