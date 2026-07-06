"""读取 / 写入 app_settings 表里的 market_store 配置。"""
from __future__ import annotations

import json
from typing import Any, Dict

from sqlalchemy import text

from app.database import engine

KEY = "market_store"

DEFAULT: Dict[str, Any] = {
    "backend": "sqlite",
    "doris": {
        "host": "127.0.0.1",
        "port": 9030,
        "http_port": 8030,
        "user": "root",
        "password": "",
        "database": "trade_assistant",
    },
}


def load() -> Dict[str, Any]:
    with engine.connect() as c:
        row = c.execute(
            text("SELECT value_json FROM app_settings WHERE key=:k"), {"k": KEY}
        ).first()
    if not row:
        return DEFAULT.copy()
    try:
        v = json.loads(row[0]) or {}
    except Exception:
        return DEFAULT.copy()
    out = {**DEFAULT, **v}
    out["doris"] = {**DEFAULT["doris"], **(v.get("doris") or {})}
    return out


def save(cfg: Dict[str, Any]) -> Dict[str, Any]:
    cur = load()
    merged = {**cur, **cfg}
    if "doris" in cfg:
        merged["doris"] = {**cur.get("doris", {}), **cfg["doris"]}
    payload = json.dumps(merged, ensure_ascii=False)
    with engine.begin() as c:
        c.execute(
            text(
                "INSERT INTO app_settings(key, value_json, updated_at) "
                "VALUES(:k, :v, datetime('now')) "
                "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, "
                "updated_at=datetime('now')"
            ),
            {"k": KEY, "v": payload},
        )
    return merged
