"""根据 app_settings.market_store.backend 返回当前应使用的 Store。"""
from __future__ import annotations

import logging
import threading
from typing import Optional

from app.store.base import MarketStore
from app.store import settings as store_settings

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_instance: Optional[MarketStore] = None
_current_backend: Optional[str] = None


def get_market_store() -> MarketStore:
    global _instance, _current_backend
    cfg = store_settings.load()
    backend = (cfg.get("backend") or "sqlite").lower()
    if _instance is not None and _current_backend == backend:
        return _instance
    with _lock:
        if _instance is not None and _current_backend == backend:
            return _instance
        _instance = _build(backend, cfg)
        _current_backend = backend
        logger.info(f"MarketStore switched to backend={backend}")
        return _instance


def reset_market_store():
    """配置变更后调用，让下次 get_market_store() 用新配置。"""
    global _instance, _current_backend
    with _lock:
        if _instance is not None:
            try:
                _instance.close()
            except Exception:
                pass
        _instance = None
        _current_backend = None


def _build(backend: str, cfg: dict) -> MarketStore:
    if backend == "doris":
        from app.store.doris_store import DorisMarketStore
        d = cfg.get("doris", {})
        return DorisMarketStore(
            host=d.get("host", "127.0.0.1"),
            port=int(d.get("port", 9030)),
            http_port=int(d.get("http_port", 8030)),
            user=d.get("user", "root"),
            password=d.get("password", ""),
            database=d.get("database", "trade_assistant"),
        )
    # default
    from app.store.sqlite_store import SqliteMarketStore
    return SqliteMarketStore()
