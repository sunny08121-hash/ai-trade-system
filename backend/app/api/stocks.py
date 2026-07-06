"""股票池与行情 API（V0.5：覆盖离线数据全字段 + 多维筛选）。"""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.data import data_service, pools as pool_module
from app.database import get_db
from app.models import DailyBar, Stock
from app.schemas import (
    DailyBarOut,
    PoolInfo,
    StockDetailOut,
    StockFacets,
    StockListResponse,
    StockOut,
    SyncRequest,
    SyncResponse,
)

router = APIRouter(prefix="/api/stocks", tags=["stocks"])


# ---------- 内置 ETF / 头部池 ----------
@router.get("/pools", response_model=List[PoolInfo])
def list_pools(db: Session = Depends(get_db)):
    """返回所有股票池：
    1) pools.py 内置静态池（ETF / 头部个股）
    2) stocks 表动态池：sz50 / hs300 / zz500 / all_a
    3) 行业大类动态池（取行业内股票数 ≥ 30 的前 20 个行业）
    """
    result: List[PoolInfo] = []

    # 1) 内置静态池
    for code, pool in pool_module.POOLS.items():
        items = [
            StockOut(
                ts_code=it["ts_code"],
                name=it["name"],
                market=it["market"],
                pool=code,
                industry=it.get("industry"),
            )
            for it in pool["items"]
        ]
        result.append(
            PoolInfo(
                code=code, name=pool["name"], market=pool["market"],
                category=pool["category"], count=len(items), items=items,
            )
        )

    # 2) stocks 表动态池：标签池 + 全 A 股
    db_pools_meta = [
        ("sz50", "上证 50（数据库）", 50),
        ("hs300", "沪深 300（数据库）", 300),
        ("zz500", "中证 500（数据库）", 500),
        ("all_a", "🌐 全 A 股（数据库）", 6000),
    ]
    for pool_code, label, expected in db_pools_meta:
        rows = (
            db.query(Stock)
            .filter(Stock.pool == pool_code, Stock.market == "A",
                    Stock.is_delisted.is_(None) | (Stock.is_delisted == 0))
            .order_by(Stock.ts_code)
            .all()
        )
        if not rows:
            continue
        items = [
            StockOut(
                ts_code=r.ts_code, name=r.name, market="A",
                pool=pool_code, industry=r.industry,
            )
            for r in rows
        ]
        result.append(PoolInfo(
            code=f"db_{pool_code}", name=label, market="A",
            category="broad" if pool_code == "all_a" else "stock",
            count=len(items), items=items,
        ))

    # 3) 行业大类动态池
    industry_rows = (
        db.query(Stock.industry, func.count(Stock.id).label("cnt"))
        .filter(Stock.market == "A",
                Stock.industry.isnot(None), Stock.industry != "",
                Stock.is_delisted.is_(None) | (Stock.is_delisted == 0))
        .group_by(Stock.industry)
        .having(func.count(Stock.id) >= 30)
        .order_by(func.count(Stock.id).desc())
        .limit(30)
        .all()
    )
    for ind, cnt in industry_rows:
        rows = (
            db.query(Stock)
            .filter(Stock.market == "A", Stock.industry == ind,
                    Stock.is_delisted.is_(None) | (Stock.is_delisted == 0))
            .order_by(Stock.ts_code)
            .all()
        )
        items = [
            StockOut(
                ts_code=r.ts_code, name=r.name, market="A",
                pool=f"ind_{ind}", industry=r.industry,
            )
            for r in rows
        ]
        result.append(PoolInfo(
            code=f"ind_{ind}", name=f"🏭 {ind}", market="A",
            category="industry", count=len(items), items=items,
        ))

    # 4) 板块动态池（创业板/科创板/北交所）
    board_rows = (
        db.query(Stock.market_type, func.count(Stock.id).label("cnt"))
        .filter(Stock.market == "A",
                Stock.market_type.isnot(None), Stock.market_type != "",
                Stock.is_delisted.is_(None) | (Stock.is_delisted == 0))
        .group_by(Stock.market_type)
        .order_by(func.count(Stock.id).desc())
        .all()
    )
    for mt, cnt in board_rows:
        rows = (
            db.query(Stock)
            .filter(Stock.market == "A", Stock.market_type == mt,
                    Stock.is_delisted.is_(None) | (Stock.is_delisted == 0))
            .order_by(Stock.ts_code)
            .limit(2000)  # 主板 3000+ 只限 2000 即可
            .all()
        )
        items = [
            StockOut(
                ts_code=r.ts_code, name=r.name, market="A",
                pool=f"board_{mt}", industry=r.industry,
            )
            for r in rows
        ]
        result.append(PoolInfo(
            code=f"board_{mt}", name=f"📋 {mt}", market="A",
            category="board", count=len(items), items=items,
        ))

    return result


# ---------- 全量股票池：分页 + 多维筛选 ----------
@router.get("/list", response_model=StockListResponse)
def list_stocks(
    keyword: Optional[str] = Query(None, description="代码 / 名称 / 拼音 / 全称"),
    industry: Optional[str] = None,
    area: Optional[str] = None,
    market_type: Optional[str] = None,
    exchange: Optional[str] = None,
    controller_type: Optional[str] = None,
    is_delisted: Optional[bool] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
):
    q = db.query(Stock)
    if keyword:
        kw = f"%{keyword.strip().lower()}%"
        q = q.filter(
            (func.lower(Stock.ts_code).like(kw))
            | (func.lower(Stock.symbol).like(kw))
            | (func.lower(Stock.name).like(kw))
            | (func.lower(Stock.pinyin).like(kw))
            | (func.lower(Stock.fullname).like(kw))
        )
    if industry:
        q = q.filter(Stock.industry == industry)
    if area:
        q = q.filter(Stock.area == area)
    if market_type:
        q = q.filter(Stock.market_type == market_type)
    if exchange:
        q = q.filter(Stock.exchange == exchange)
    if controller_type:
        q = q.filter(Stock.controller_type == controller_type)
    if is_delisted is not None:
        q = q.filter(Stock.is_delisted == is_delisted)

    total = q.count()
    rows = (
        q.order_by(Stock.ts_code)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return StockListResponse(
        total=total,
        page=page,
        page_size=page_size,
        items=[StockOut.model_validate(r) for r in rows],
    )


# ---------- 筛选维度统计（前端下拉用） ----------
@router.get("/facets", response_model=StockFacets)
def facets(db: Session = Depends(get_db)):
    def _grp(col):
        return [
            {"name": n or "未知", "count": c}
            for n, c in db.query(col, func.count())
            .group_by(col)
            .order_by(func.count().desc())
            .all()
            if n is not None and n != ""
        ]

    total = db.query(func.count(Stock.id)).scalar() or 0
    delisted = db.query(func.count(Stock.id)).filter(Stock.is_delisted == True).scalar() or 0  # noqa: E712
    return StockFacets(
        industries=_grp(Stock.industry)[:50],
        areas=_grp(Stock.area),
        market_types=_grp(Stock.market_type),
        exchanges=_grp(Stock.exchange),
        controller_types=_grp(Stock.controller_type),
        total=total,
        delisted_count=delisted,
    )


# ---------- 同步 ----------
@router.post("/sync", response_model=SyncResponse)
def sync(req: SyncRequest, db: Session = Depends(get_db)):
    try:
        r = data_service.sync_pool(db, req.pool, req.ts_codes, req.start_date, req.end_date)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    return SyncResponse(
        success=r["failed_codes"] == 0,
        total_codes=r["total_codes"],
        success_codes=r["success_codes"],
        failed_codes=r["failed_codes"],
        failed_list=r["failed_list"],
        message=f"同步完成：成功 {r['success_codes']}，失败 {r['failed_codes']}",
    )


# ---------- 单只行情 ----------
@router.get("/{ts_code}/bars", response_model=List[DailyBarOut])
def bars(
    ts_code: str,
    start_date: Optional[str] = Query(None, description="YYYYMMDD 或 YYYY-MM-DD"),
    end_date: Optional[str] = Query(None, description="YYYYMMDD 或 YYYY-MM-DD"),
    adj: str = Query("auto", description="复权类型：none / qfq / hfq / auto（自动选最佳）"),
    db: Session = Depends(get_db),
):
    """查询日线。adj=auto 时按 qfq → none → hfq 顺序自动选有数据的复权类型。"""
    candidates = [adj] if adj != "auto" else ["qfq", "none", "hfq"]
    for a in candidates:
        q = db.query(DailyBar).filter(DailyBar.ts_code == ts_code, DailyBar.adj_type == a)
        if start_date:
            sd = start_date.replace("-", "")
            q = q.filter(DailyBar.trade_date >= f"{sd[:4]}-{sd[4:6]}-{sd[6:8]}")
        if end_date:
            ed = end_date.replace("-", "")
            q = q.filter(DailyBar.trade_date <= f"{ed[:4]}-{ed[4:6]}-{ed[6:8]}")
        rows = q.order_by(DailyBar.trade_date).all()
        if rows:
            return rows
    return []


# ---------- 股票详情档案 ----------
@router.get("/{ts_code}/detail", response_model=StockDetailOut)
def detail(ts_code: str, db: Session = Depends(get_db)):
    s = db.query(Stock).filter(Stock.ts_code == ts_code).first()
    if not s:
        raise HTTPException(status_code=404, detail=f"未找到 {ts_code}")
    return StockDetailOut.model_validate(s)


# ---------- 老搜索（保留兼容） ----------
@router.get("/search", response_model=List[StockOut])
def search(keyword: str = Query(..., min_length=1), db: Session = Depends(get_db)):
    """全库搜索：先查 stocks 表，没结果再回退到内置池。"""
    kw = f"%{keyword.strip().lower()}%"
    rows = (
        db.query(Stock)
        .filter(
            (func.lower(Stock.ts_code).like(kw))
            | (func.lower(Stock.symbol).like(kw))
            | (func.lower(Stock.name).like(kw))
            | (func.lower(Stock.pinyin).like(kw))
        )
        .order_by(Stock.ts_code)
        .limit(100)
        .all()
    )
    if rows:
        return [StockOut.model_validate(r) for r in rows]

    # fallback 内置池
    out = []
    kw_raw = keyword.strip().lower()
    for it in pool_module.all_items_unique():
        if kw_raw in it["ts_code"].lower() or kw_raw in it["name"].lower():
            out.append(
                StockOut(
                    ts_code=it["ts_code"],
                    name=it["name"],
                    market=it["market"],
                    pool="",
                    industry=it.get("industry"),
                )
            )
    return out[:100]
