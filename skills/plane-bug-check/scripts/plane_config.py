#!/usr/bin/env python3
"""Load local Plane connection settings without storing them in this repository."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

PLACEHOLDER_RE = re.compile(r"^<[^>]+>$")
KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
KNOWN_KEYS = (
    "PLANE_BASE",
    "PLANE_WEB_BASE",
    "PLANE_WORKSPACE",
    "PLANE_PROJECT_ID",
    "PLANE_ISSUE_PREFIX",
    "PLANE_ME_EMAIL",
    "PLANE_ACTIVE_STATE",
    "PLANE_INITIAL_STATE",
    "PLANE_RESOLVED_STATE",
    "PLANE_CLOSED_STATE",
    "PLANE_CLOSE_FROM",
    "PLANE_CLOSE_TO",
    "PLANE_TESTER_PROPERTY",
    "PLANE_BUG_TYPE",
    "PLANE_PRODUCT_NAME",
    "PLANE_FORBIDDEN_PRODUCT_NAMES",
    "PLANE_PROPERTY_NAMES",
    "PLANE_TOKEN_FILE",
    "PLANE_CACHE_FILE",
    "PLANE_CACHE_TTL",
    "PLANE_REQUIRE_NOTIFICATION_ACTIVITIES",
)


def codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).expanduser()


def config_path() -> Path:
    override = os.environ.get("PLANE_CONFIG_FILE")
    if override:
        return Path(override).expanduser()
    return codex_home() / "plane" / "config.env"


def is_placeholder(value: str | None) -> bool:
    return bool(value and PLACEHOLDER_RE.fullmatch(value.strip()))


def read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key not in KNOWN_KEYS or not KEY_RE.fullmatch(key):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        values[key] = value
    return values


def get_settings() -> dict[str, str]:
    settings = read_env_file(config_path())
    for key in KNOWN_KEYS:
        if os.environ.get(key):
            settings[key] = os.environ[key]

    base = settings.get("PLANE_BASE", "").strip()
    web_base = settings.get("PLANE_WEB_BASE", "").strip()
    if not web_base and base and not is_placeholder(base):
        web_base = base.removesuffix("/api/v1").removesuffix("/api")
    if web_base:
        settings["PLANE_WEB_BASE"] = web_base.rstrip("/")

    token_file = settings.get("PLANE_TOKEN_FILE", "").strip()
    if not token_file:
        settings["PLANE_TOKEN_FILE"] = str(codex_home() / "plane" / "token")

    workspace = settings.get("PLANE_WORKSPACE", "").strip()
    cache_file = settings.get("PLANE_CACHE_FILE", "").strip()
    if not cache_file and workspace and not is_placeholder(workspace):
        cache_root = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")).expanduser()
        cache_file = str(cache_root / "plane" / f"{workspace}.json")
    if cache_file:
        settings["PLANE_CACHE_FILE"] = cache_file

    settings.setdefault("PLANE_CACHE_TTL", "600")
    settings.setdefault("PLANE_PROPERTY_NAMES", "{}")
    if not settings.get("PLANE_CLOSE_FROM") and settings.get("PLANE_RESOLVED_STATE"):
        settings["PLANE_CLOSE_FROM"] = settings["PLANE_RESOLVED_STATE"]
    if not settings.get("PLANE_CLOSE_TO") and settings.get("PLANE_CLOSED_STATE"):
        settings["PLANE_CLOSE_TO"] = settings["PLANE_CLOSED_STATE"]
    return settings


def require(settings: dict[str, str], *keys: str) -> None:
    missing = [key for key in keys if not settings.get(key) or is_placeholder(settings[key])]
    if missing:
        raise ValueError(
            "缺少 Plane 配置：" + ", ".join(missing)
            + f"。请设置环境变量，或在 {config_path()} 中配置（不要提交到 Git）。"
        )


def load_token(settings: dict[str, str] | None = None) -> str:
    settings = settings or get_settings()
    token = os.environ.get("PLANE_API_TOKEN", "").strip()
    if token:
        return token
    token_file = Path(settings.get("PLANE_TOKEN_FILE", "")).expanduser()
    if token_file.is_file():
        token = token_file.read_text(encoding="utf-8").strip()
        if token:
            return token
    raise ValueError(
        "缺少 Plane token：请设置 PLANE_API_TOKEN，或在 PLANE_TOKEN_FILE"
        f"（默认 {token_file}）中写入 token（chmod 600）。"
    )


def property_names(settings: dict[str, str]) -> dict[str, str]:
    raw = settings.get("PLANE_PROPERTY_NAMES", "{}").strip() or "{}"
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ValueError("PLANE_PROPERTY_NAMES 必须是 JSON 对象") from error
    if not isinstance(value, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in value.items()):
        raise ValueError("PLANE_PROPERTY_NAMES 必须是字符串到字符串的 JSON 对象")
    return value


def product_display(settings: dict[str, str]) -> str:
    value = settings.get("PLANE_PRODUCT_NAME", "").strip()
    return "" if is_placeholder(value) else value
