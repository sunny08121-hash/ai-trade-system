"""仪表盘聚合 API：一次请求拿到全局概览。"""
from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter

from app.api import screener as screener_api
from app.data import pools as pool_module
from app.store import factory
from app.store.sqlite_store import SqliteMarketStore

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/overview")
def overview() -> Dict[str, Any]:
    sq = SqliteMarketStore()
    sql_stats = sq.stats()
    cur_store = factory.get_market_store()
    cur_stats = cur_store.stats() if cur_store.backend != "sqlite" else sql_stats

    facets = sq.stock_facets()
    strategies = screener_api.list_strategies()

    # ETF / 内置池
    pools_meta = []
    for code, p in pool_module.POOLS.items():
        pools_meta.append({
            "code": code,
            "name": p["name"],
            "market": p["market"],
            "category": p["category"],
            "count": len(p["items"]),
        })
    etf_count = sum(p["count"] for p in pools_meta if p["category"] == "etf")
    builtin_total = sum(p["count"] for p in pools_meta)

    # 最新一天的市场情绪：取 daily_factors 最新日的简单聚合
    sentiment = _market_sentiment()

    # 行业 top 5
    industries_top = facets.get("industries", [])[:6]

    return {
        "current_backend": cur_store.backend,
        "store": {
            "current": cur_stats,
            "sqlite": sql_stats,
        },
        "stocks": {
            "total": facets["total"],
            "delisted": facets["delisted_count"],
            "industries": len(facets["industries"]),
            "exchanges": facets["exchanges"],
            "market_types": facets["market_types"],
            "controller_types": facets["controller_types"],
        },
        "industries_top": industries_top,
        "builtin_pools": pools_meta,
        "builtin_pool_summary": {
            "pool_count": len(pools_meta),
            "stock_total": builtin_total,
            "etf_count": etf_count,
        },
        "strategy_summary": {
            "screener_count": len(strategies),
            "screener_categories": _category_counts(strategies),
        },
        "sentiment": sentiment,
    }


def _category_counts(strategies):
    cnt: Dict[str, int] = {}
    for s in strategies:
        k = s.get("tag") or "其他"
        cnt[k] = cnt.get(k, 0) + 1
    return [{"name": k, "count": v} for k, v in cnt.items()]


def _market_sentiment() -> Dict[str, Any]:
    """读取因子表最新一天的情绪指标。"""
    from sqlalchemy import text
    from app.database import engine
    with engine.connect() as c:
        row = c.execute(text(
            "SELECT MAX(trade_date) FROM daily_factors"
        )).first()
        latest = row[0] if row else None
        if not latest:
            return {"latest_date": None}
        rows = c.execute(text("""
            SELECT
              COUNT(*) AS cnt,
              SUM(CASE WHEN pct_chg > 0 THEN 1 ELSE 0 END) AS up_cnt,
              SUM(CASE WHEN pct_chg < 0 THEN 1 ELSE 0 END) AS down_cnt,
              SUM(CASE WHEN pct_chg >= 9.5 THEN 1 ELSE 0 END) AS limit_up,
              SUM(CASE WHEN pct_chg <= -9.5 THEN 1 ELSE 0 END) AS limit_down,
              AVG(pct_chg) AS avg_pct,
              SUM(CASE WHEN above_ma20=1 THEN 1 ELSE 0 END) AS above_ma20,
              SUM(CASE WHEN above_ma60=1 THEN 1 ELSE 0 END) AS above_ma60,
              SUM(CASE WHEN new_high_60d=1 THEN 1 ELSE 0 END) AS new_high_60d,
              SUM(CASE WHEN new_low_60d=1 THEN 1 ELSE 0 END) AS new_low_60d,
              SUM(amount) AS total_amount
            FROM daily_factors
            WHERE trade_date = :d
        """), {"d": latest}).mappings().first()
        if not rows:
            return {"latest_date": str(latest)}

        d = dict(rows)
        d["latest_date"] = str(latest)
        d["total_amount_yi"] = round((d.get("total_amount") or 0) / 1e8, 1)
        return d
