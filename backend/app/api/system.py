"""系统设置 API：双数据库后端配置、测试、切换、迁移。"""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.store import factory, settings as store_settings
from app.store.sqlite_store import SqliteMarketStore

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/system", tags=["system"])


class DorisConfig(BaseModel):
    host: str = "127.0.0.1"
    port: int = 9030
    http_port: int = 8030
    user: str = "root"
    password: str = ""
    database: str = "trade_assistant"


class MarketStoreConfig(BaseModel):
    backend: str = Field("sqlite", description="sqlite | doris")
    doris: DorisConfig = DorisConfig()


@router.get("/store/config", response_model=MarketStoreConfig)
def get_config():
    cfg = store_settings.load()
    return MarketStoreConfig(**cfg)


@router.post("/store/config", response_model=MarketStoreConfig)
def save_config(req: MarketStoreConfig):
    """仅保存配置（不切换）。"""
    cfg = store_settings.save(req.model_dump())
    return MarketStoreConfig(**cfg)


@router.post("/store/test")
def test_connection(req: MarketStoreConfig):
    """测试连接（不保存配置）。"""
    if req.backend == "sqlite":
        s = SqliteMarketStore()
        return s.ping()
    if req.backend == "doris":
        try:
            from app.store.doris_store import DorisMarketStore
        except RuntimeError as e:
            raise HTTPException(status_code=500, detail=str(e))
        d = req.doris
        s = DorisMarketStore(d.host, d.port, d.http_port, d.user, d.password, d.database)
        return s.ping()
    raise HTTPException(status_code=400, detail=f"unknown backend: {req.backend}")


class SwitchRequest(BaseModel):
    backend: str
    init_schema: bool = True


@router.post("/store/switch")
def switch_backend(req: SwitchRequest):
    """切换后端（先 ping 再保存）。"""
    cfg = store_settings.load()
    cfg["backend"] = req.backend
    if req.backend == "doris":
        try:
            from app.store.doris_store import DorisMarketStore
        except RuntimeError as e:
            raise HTTPException(status_code=500, detail=str(e))
        d = cfg.get("doris") or {}
        s = DorisMarketStore(d.get("host"), d.get("port"), d.get("http_port"),
                             d.get("user"), d.get("password"), d.get("database"))
        ping = s.ping()
        if not ping.get("ok"):
            raise HTTPException(status_code=400, detail=f"Doris ping 失败：{ping.get('message')}")
        if req.init_schema:
            try:
                s.init_schema()
            except Exception as e:
                logger.warning(f"init_schema failed: {e}")
    store_settings.save(cfg)
    factory.reset_market_store()
    new_store = factory.get_market_store()
    return {
        "ok": True,
        "backend": new_store.backend,
        "stats": new_store.stats(),
    }


@router.get("/store/stats")
def get_stats():
    """当前后端 + 双后端数据概览。"""
    sqlite = SqliteMarketStore().stats()
    cur = factory.get_market_store()
    cfg = store_settings.load()
    out = {
        "current_backend": cur.backend,
        "sqlite": sqlite,
    }
    # 如果配置过 doris，尝试也拉一下它的 stats
    if cfg.get("backend") == "doris" or cfg.get("doris", {}).get("host"):
        try:
            from app.store.doris_store import DorisMarketStore
            d = cfg["doris"]
            ds = DorisMarketStore(d["host"], d["port"], d["http_port"], d["user"],
                                  d["password"], d["database"])
            ping = ds.ping()
            if ping["ok"]:
                out["doris"] = ds.stats()
                out["doris"]["ping"] = ping
            else:
                out["doris"] = {"backend": "doris", "ping": ping}
        except Exception as e:
            out["doris"] = {"backend": "doris", "error": str(e)}
    return out


# ======== 数据迁移：SQLite → Doris ========
class MigrateRequest(BaseModel):
    tables: Optional[list[str]] = None       # 默认全部
    batch_size: int = 5000
    start_date: Optional[str] = None         # 仅 daily_bars / daily_factors
    init_schema: bool = True


@router.post("/store/migrate_to_doris")
def migrate_to_doris(req: MigrateRequest):
    """把 SQLite 当前数据搬到 Doris。"""
    cfg = store_settings.load()
    try:
        from app.store.doris_store import DorisMarketStore
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    d = cfg.get("doris") or {}
    if not d.get("host"):
        raise HTTPException(status_code=400, detail="请先在 /api/system/store/config 配置 Doris 连接")
    ds = DorisMarketStore(d["host"], d["port"], d["http_port"], d["user"],
                          d["password"], d["database"])
    p = ds.ping()
    if not p["ok"]:
        raise HTTPException(status_code=400, detail=f"Doris 不通：{p['message']}")
    if req.init_schema:
        ds.init_schema()

    from app.store.migrator import migrate_sqlite_to_doris
    summary = migrate_sqlite_to_doris(
        ds,
        tables=req.tables,
        batch_size=req.batch_size,
        start_date=req.start_date,
    )
    return summary
