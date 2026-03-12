from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    _env_path = Path(__file__).resolve().parent.parent.parent / ".env"
    if _env_path.exists():
        load_dotenv(_env_path)
except ImportError:
    pass


def get_env(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


def get_env_bool(key: str, default: bool = False) -> bool:
    return get_env(key, str(default)).lower() in ("true", "1", "yes")


def get_env_int(key: str, default: int = 0) -> int:
    try:
        return int(get_env(key, str(default)))
    except ValueError:
        return default
