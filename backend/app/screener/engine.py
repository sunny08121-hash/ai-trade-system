"""智能选股执行引擎。

数据来源：
- 基本面（PE/PB/市值/最新涨跌幅）：腾讯 qt.gtimg.cn 实时行情（A 股）
- 历史行情：本地 SQLite（已导入 700 万+ 行）

支持的过滤条件：
- pe_lt / pe_gt / pb_lt / pb_gt
- total_mv_gt / total_mv_lt
- consecutive_down_days / consecutive_up_days
- recent_window + recent_pct_lt / recent_drawdown_lt（近 N 日）
- date_range + range_pct_lt / range_drawdown_lt（任意区间）
- pool / limit / order_by / order_desc
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import pandas as pd
from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from app.data import pools as pool_module, realtime_quote
from app.data.data_service import query_bars_df
from app.models import DailyBar, Stock

logger = logging.getLogger(__name__)


def _consec_down_days(closes: pd.Series) -> int:
    n = 0
    for i in range(len(closes) - 1, 0, -1):
        if closes.iloc[i] < closes.iloc[i - 1]:
            n += 1
        else:
            break
    return n


def _consec_up_days(closes: pd.Series) -> int:
    n = 0
    for i in range(len(closes) - 1, 0, -1):
        if closes.iloc[i] > closes.iloc[i - 1]:
            n += 1
        else:
            break
    return n


def _normalize_date(d: str) -> str:
    s = str(d).replace("-", "")[:8]
    if len(s) != 8:
        return ""
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}"


def _resolve_candidates(db: Session, pool_code: Optional[str]) -> List[Dict[str, Any]]:
    """根据 pool_code 决定候选标的。

    pool_code 为空或 'all_a' 时，从数据库取所有 A 股；
    否则从静态 pools.py 取（兼容老逻辑）。
    """
    if not pool_code or pool_code in ("all", "all_a"):
        rows = db.query(Stock).filter(Stock.market == "A").all()
        return [{"ts_code": r.ts_code, "name": r.name, "industry": r.industry, "market": r.market} for r in rows]

    # 静态 pool（hk_etf / a_tech_etf 等）
    try:
        pool = pool_module.get_pool(pool_code)
        return [it for it in pool["items"] if it["market"] == "A"]
    except KeyError:
        # 数据库 pool（hs300 / zz500 / sz50 / priority 等）
        rows = db.query(Stock).filter(Stock.pool == pool_code, Stock.market == "A").all()
        return [{"ts_code": r.ts_code, "name": r.name, "industry": r.industry, "market": r.market} for r in rows]


def run_screen(db: Session, filters: Dict[str, Any]) -> List[Dict[str, Any]]:
    pool_code = filters.get("pool")
    candidates = _resolve_candidates(db, pool_code)
    if not candidates:
        return []

    ts_codes = [it["ts_code"] for it in candidates]

    # 实时基本面快照（PE/PB/市值/今日涨跌）
    basic_df: Optional[pd.DataFrame] = None
    need_basic = any(filters.get(k) is not None for k in [
        "pe_lt", "pe_gt", "pb_lt", "pb_gt", "total_mv_gt", "total_mv_lt"
    ])
    if need_basic:
        try:
            basic_df = realtime_quote.get_a_basic_snapshot(ts_codes)
        except Exception as e:
            logger.warning(f"realtime quote failed: {e}")

    window = int(filters.get("recent_window", 5))
    limit = int(filters.get("limit", 20))
    order_by = filters.get("order_by")
    order_desc = bool(filters.get("order_desc", False))

    pe_lt = filters.get("pe_lt"); pe_gt = filters.get("pe_gt")
    pb_lt = filters.get("pb_lt"); pb_gt = filters.get("pb_gt")
    total_mv_gt = filters.get("total_mv_gt"); total_mv_lt = filters.get("total_mv_lt")
    recent_drawdown_lt = filters.get("recent_drawdown_lt")
    recent_pct_lt = filters.get("recent_pct_lt")
    consec_down = filters.get("consecutive_down_days")
    consec_up = filters.get("consecutive_up_days")

    # 任意区间筛选
    date_start = _normalize_date(filters.get("date_start") or "") or None
    date_end = _normalize_date(filters.get("date_end") or "") or None
    range_pct_lt = filters.get("range_pct_lt")           # 区间累计涨跌幅 < x（小数）
    range_pct_gt = filters.get("range_pct_gt")
    range_drawdown_lt = filters.get("range_drawdown_lt") # 区间从最高点回撤 < x（负值）

    # 用一条 SQL 一次性拿到所有标的的区间 first / last / peak / trough
    range_stats: Dict[str, Dict[str, float]] = {}
    if date_start and date_end:
        # 用窗口函数：每只标的的首日 / 末日 close 与极值
        sql = """
        WITH ranked AS (
          SELECT ts_code, trade_date, close,
                 ROW_NUMBER() OVER (PARTITION BY ts_code ORDER BY trade_date ASC) AS rn_asc,
                 ROW_NUMBER() OVER (PARTITION BY ts_code ORDER BY trade_date DESC) AS rn_desc,
                 MAX(close) OVER (PARTITION BY ts_code) AS peak,
                 MIN(close) OVER (PARTITION BY ts_code) AS trough
          FROM daily_bars
          WHERE trade_date >= :d0 AND trade_date <= :d1
        )
        SELECT ts_code,
               MAX(CASE WHEN rn_asc = 1 THEN close END) AS first_close,
               MAX(CASE WHEN rn_desc = 1 THEN close END) AS last_close,
               MAX(peak) AS peak,
               MIN(trough) AS trough
        FROM ranked
        GROUP BY ts_code
        """
        from sqlalchemy import text
        result = db.execute(text(sql), {"d0": date_start, "d1": date_end})
        for r in result:
            range_stats[r[0]] = {
                "first": float(r[1]) if r[1] is not None else None,
                "last": float(r[2]) if r[2] is not None else None,
                "peak": float(r[3]) if r[3] is not None else None,
                "trough": float(r[4]) if r[4] is not None else None,
            }

    rows: List[Dict[str, Any]] = []

    # 性能优化：候选 > 500 时，跳过逐只的 query_bars_df（避免 5800 次 SQL）
    # 只在确实需要"近 N 日 / 连涨连跌"时才逐只查
    need_recent = any(filters.get(k) is not None for k in [
        "recent_pct_lt", "recent_drawdown_lt",
        "consecutive_down_days", "consecutive_up_days",
    ])
    skip_per_stock = (len(candidates) > 500 and not need_recent)

    for it in candidates:
        ts_code = it["ts_code"]

        pe = pb = total_mv = circ_mv = pct_chg_today = None
        if basic_df is not None and not basic_df.empty:
            row = basic_df[basic_df["ts_code"] == ts_code]
            if not row.empty:
                r = row.iloc[0]
                pe = float(r["pe"]) if pd.notna(r.get("pe")) else None
                pb = float(r["pb"]) if pd.notna(r.get("pb")) else None
                total_mv = float(r["total_mv"]) if pd.notna(r.get("total_mv")) else None
                circ_mv = float(r["circ_mv"]) if pd.notna(r.get("circ_mv")) else None
                pct_chg_today = float(r["pct_chg"]) if pd.notna(r.get("pct_chg")) else None

        # 近 N 日数据（仅在需要时）
        recent_pct = recent_drawdown = None
        cdd = cud = 0
        has_local = False
        if not skip_per_stock:
            df = query_bars_df(db, ts_code).tail(max(window + 5, 30))
            has_local = not df.empty
            if has_local and len(df) >= 2:
                tail = df.tail(window + 1)
                if len(tail) >= 2:
                    first_close = float(tail["close"].iloc[0])
                    last_close = float(tail["close"].iloc[-1])
                    if first_close > 0:
                        recent_pct = last_close / first_close - 1
                    peak = float(tail["close"].max())
                    if peak > 0:
                        recent_drawdown = last_close / peak - 1
                cdd = _consec_down_days(df["close"])
                cud = _consec_up_days(df["close"])

        # 区间统计
        range_pct = None
        range_dd = None
        if range_stats and ts_code in range_stats:
            stat = range_stats[ts_code]
            if stat.get("first") and stat.get("last"):
                range_pct = stat["last"] / stat["first"] - 1
            if stat.get("peak") and stat.get("last"):
                range_dd = stat["last"] / stat["peak"] - 1
            has_local = True

        # ---- 应用过滤 ----
        if pe_lt is not None and (pe is None or pe >= pe_lt or pe <= 0):
            continue
        if pe_gt is not None and (pe is None or pe <= pe_gt):
            continue
        if pb_lt is not None and (pb is None or pb >= pb_lt):
            continue
        if pb_gt is not None and (pb is None or pb <= pb_gt):
            continue
        if total_mv_gt is not None and (total_mv is None or total_mv <= total_mv_gt):
            continue
        if total_mv_lt is not None and (total_mv is None or total_mv >= total_mv_lt):
            continue
        if recent_drawdown_lt is not None and (recent_drawdown is None or recent_drawdown > recent_drawdown_lt):
            continue
        if recent_pct_lt is not None and (recent_pct is None or recent_pct > recent_pct_lt):
            continue
        if consec_down is not None and cdd < int(consec_down):
            continue
        if consec_up is not None and cud < int(consec_up):
            continue
        if range_pct_lt is not None and (range_pct is None or range_pct > range_pct_lt):
            continue
        if range_pct_gt is not None and (range_pct is None or range_pct < range_pct_gt):
            continue
        if range_drawdown_lt is not None and (range_dd is None or range_dd > range_drawdown_lt):
            continue

        out_row: Dict[str, Any] = {
            "ts_code": ts_code,
            "name": it["name"],
            "industry": it.get("industry"),
            "pe": pe, "pb": pb,
            "total_mv_yi": total_mv, "circ_mv_yi": circ_mv,
            "pct_chg_today": pct_chg_today,
            f"recent_{window}d_pct": round(recent_pct * 100, 2) if recent_pct is not None else None,
            f"recent_{window}d_drawdown": round(recent_drawdown * 100, 2) if recent_drawdown is not None else None,
            "consec_down_days": cdd,
            "consec_up_days": cud,
            "has_local_data": has_local,
        }
        if range_pct is not None:
            out_row["range_pct"] = round(range_pct * 100, 2)
            out_row["range_drawdown"] = round(range_dd * 100, 2) if range_dd is not None else None
        rows.append(out_row)

    if order_by:
        key_map = {
            "pe": "pe", "pb": "pb",
            "total_mv": "total_mv_yi",
            "recent_pct": f"recent_{window}d_pct",
            "drawdown": f"recent_{window}d_drawdown",
            "range_pct": "range_pct",
            "range_drawdown": "range_drawdown",
        }
        key = key_map.get(order_by)
        if key:
            rows.sort(
                key=lambda x: (x.get(key) is None, x.get(key) if x.get(key) is not None else 0),
                reverse=order_desc,
            )

    return rows[:limit]
