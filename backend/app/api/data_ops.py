"""数据扩容 API：批量拉取指数成分股 + 历史行情。"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.data import data_service
from app.data.index_constituents import PRESET_INDEX_POOLS, fetch_index_cons
from app.database import get_db
from app.models import Stock

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/data_ops", tags=["data_ops"])


class ImportIndexReq(BaseModel):
    index_key: str  # hs300 / zz500 / sz50
    sync_history: bool = False
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    max_codes: Optional[int] = None  # 可限制只拉前 N 只（节省时间）


class ImportIndexResp(BaseModel):
    success: bool
    pool_code: str
    total_added: int          # 新加入数据库的标的数
    total_existed: int        # 已存在的
    history_synced: int = 0
    history_failed: int = 0
    failed_list: List[str] = []
    message: str = ""


@router.get("/preset_indexes")
def list_preset_indexes():
    return [
        {"key": k, "name": v["name"], "index": v["index"]}
        for k, v in PRESET_INDEX_POOLS.items()
    ]


@router.post("/import_index", response_model=ImportIndexResp)
def import_index(req: ImportIndexReq, db: Session = Depends(get_db)):
    """从指数拉取成分股入库（可选同步历史行情）。"""
    if req.index_key not in PRESET_INDEX_POOLS:
        raise HTTPException(400, f"未知 index_key: {req.index_key}")
    cfg = PRESET_INDEX_POOLS[req.index_key]
    pool_code = req.index_key

    try:
        cons = fetch_index_cons(cfg["index"])
    except Exception as e:
        raise HTTPException(500, f"拉取成分股失败：{e}")

    if req.max_codes:
        cons = cons[: req.max_codes]

    added = 0
    existed = 0
    for it in cons:
        st = db.query(Stock).filter(Stock.ts_code == it["ts_code"]).first()
        if st is None:
            st = Stock(
                ts_code=it["ts_code"],
                name=it["name"],
                market="A",
                pool=pool_code,
                industry=cfg["industry_default"],
            )
            db.add(st)
            try:
                db.flush()        # 立即 flush 触发唯一约束检查
                added += 1
            except Exception:
                db.rollback()     # 同一 ts_code 已被插入，回滚后视为已存在
                existed += 1
        else:
            existed += 1
    db.commit()

    history_synced = 0
    history_failed = 0
    failed_list: List[str] = []

    if req.sync_history:
        end_date = req.end_date or datetime.now().strftime("%Y%m%d")
        start_date = req.start_date or (datetime.now() - timedelta(days=365 * 2)).strftime("%Y%m%d")
        for it in cons:
            ok, n, msg = data_service.sync_one(db, it["ts_code"], "A", start_date, end_date)
            if ok:
                history_synced += 1
            else:
                history_failed += 1
                failed_list.append(f"{it['ts_code']}({msg})")
                if len(failed_list) > 30:
                    failed_list.append("... (truncated)")
                    break

    return ImportIndexResp(
        success=True,
        pool_code=pool_code,
        total_added=added,
        total_existed=existed,
        history_synced=history_synced,
        history_failed=history_failed,
        failed_list=failed_list,
        message=f"{cfg['name']}：新增 {added} 只，已存在 {existed} 只" + (f"，历史同步成功 {history_synced}，失败 {history_failed}" if req.sync_history else ""),
    )


class DBStatsResp(BaseModel):
    total_stocks: int
    total_bars: int
    pool_breakdown: List[dict]


@router.get("/stats", response_model=DBStatsResp)
def db_stats(db: Session = Depends(get_db)):
    from app.models import DailyBar
    from sqlalchemy import func

    total_stocks = db.query(func.count(Stock.id)).scalar() or 0
    total_bars = db.query(func.count(DailyBar.id)).scalar() or 0
    pool_rows = db.query(Stock.pool, func.count(Stock.id)).group_by(Stock.pool).all()
    return DBStatsResp(
        total_stocks=total_stocks,
        total_bars=total_bars,
        pool_breakdown=[{"pool": p or "(空)", "count": c} for p, c in pool_rows],
    )
