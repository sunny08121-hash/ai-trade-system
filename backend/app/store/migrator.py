"""SQLite → Doris 数据迁移。

走 StreamLoad（HTTP）：5000 行/批，5800 标的 × 2 复权 × 470 天 ≈ 540 万行，
预计 1~3 分钟完成（取决于网络/Doris 集群）。
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any, Dict, List, Optional

from sqlalchemy import text

from app.database import engine
from app.store.doris_store import DorisMarketStore

logger = logging.getLogger(__name__)


# 目标表的列白名单（避免 SQLite 多出来的 id 等被发送到 Doris）
TARGET_COLUMNS = {
    "stocks": [
        "ts_code", "symbol", "name", "fullname", "enname", "pinyin", "area",
        "industry", "market_type", "exchange", "market", "pool",
        "list_date", "delist_date", "is_delisted",
        "actual_controller", "controller_type", "list_status", "updated_at",
    ],
    "stock_snapshots": [
        "ts_code", "name", "close", "pre_close", "open", "high", "low",
        "pct_chg", "turnover_rate", "pe", "pb", "total_mv", "circ_mv",
        "snapshot_date", "updated_at",
    ],
    "daily_bars": [
        "ts_code", "trade_date", "adj_type",
        "open", "high", "low", "close", "pre_close", "change", "pct_chg",
        "amplitude", "turnover_rate", "vol", "amount",
    ],
    "daily_factors": [
        "ts_code", "trade_date", "close", "pct_chg", "turnover_rate", "amplitude",
        "vol", "amount",
        "ma5", "ma10", "ma20", "ma60", "ma250",
        "ret_5d", "ret_10d", "ret_20d", "ret_60d", "ret_120d", "ret_250d",
        "high_60d", "low_60d", "high_250d", "low_250d",
        "drawdown_60d", "drawdown_250d", "pct_from_low_250d",
        "vol_ratio_20d", "avg_amount_20d", "volatility_20d",
        "consec_up", "consec_down",
        "above_ma20", "above_ma60", "golden_cross_ma5_20",
        "new_high_60d", "new_low_60d", "new_high_250d", "new_low_250d",
    ],
}

# 默认只迁 qfq（前复权）；用户可指定 adj_types 同时迁多种
DEFAULT_ADJ_TYPES = ["qfq"]


def _build_select(table: str, where_extra: str = "", adj_types: Optional[List[str]] = None) -> str:
    cols = TARGET_COLUMNS[table]
    # SQLite 中 change 是关键字，需要引号
    select_cols = ", ".join(f'"{c}"' if c == "change" else c for c in cols)
    sql = f"SELECT {select_cols} FROM {table}"
    where: List[str] = []
    if table == "daily_bars":
        types = adj_types or DEFAULT_ADJ_TYPES
        placeholders = ",".join(f"'{a}'" for a in types)
        where.append(f"adj_type IN ({placeholders})")
    if where_extra:
        where.append(where_extra)
    if where:
        sql += " WHERE " + " AND ".join(where)
    return sql


def _stream_rows(sql: str, params: Dict[str, Any], batch_size: int):
    with engine.connect() as c:
        cur = c.execution_options(yield_per=batch_size).execute(text(sql), params)
        keys = list(cur.keys())
        buf: List[Dict[str, Any]] = []
        for row in cur:
            buf.append({k: row[i] for i, k in enumerate(keys)})
            if len(buf) >= batch_size:
                yield buf
                buf = []
        if buf:
            yield buf


def _serialize(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for r in rows:
        nr = {}
        for k, v in r.items():
            if v is None:
                nr[k] = None
            elif hasattr(v, "isoformat"):
                nr[k] = v.isoformat()
            else:
                nr[k] = v
        out.append(nr)
    return out


def migrate_sqlite_to_doris(
    ds: DorisMarketStore,
    tables: Optional[List[str]] = None,
    batch_size: int = 5000,
    start_date: Optional[str] = None,
    adj_types: Optional[List[str]] = None,
) -> Dict[str, Any]:
    summary: Dict[str, Any] = {"tables": {}}
    t_total = time.time()

    plans: List[tuple] = []
    where_date = ""
    params: Dict[str, Any] = {}
    if start_date:
        sd = start_date.replace("-", "")
        sd_iso = f"{sd[:4]}-{sd[4:6]}-{sd[6:8]}"
        where_date = "trade_date >= :sd"
        params["sd"] = sd_iso

    plans.append(("stocks", _build_select("stocks"), {}))
    plans.append(("stock_snapshots", _build_select("stock_snapshots"), {}))
    plans.append((
        "daily_bars",
        _build_select("daily_bars", where_extra=where_date, adj_types=adj_types),
        params,
    ))
    plans.append((
        "daily_factors",
        _build_select("daily_factors", where_extra=where_date),
        params,
    ))

    for table, sql, p in plans:
        if tables and table not in tables:
            continue
        t0 = time.time()
        total = 0
        try:
            for batch in _stream_rows(sql, p, batch_size):
                payload = _serialize(batch)
                ds._stream_load(table, payload)
                total += len(payload)
                if total % (batch_size * 10) == 0:
                    logger.info(f"{table}: streamed {total} rows")
            summary["tables"][table] = {"rows": total, "took_s": round(time.time() - t0, 1)}
        except Exception as e:
            summary["tables"][table] = {"rows": total, "error": str(e), "took_s": round(time.time() - t0, 1)}
            logger.exception(f"migrate {table} failed")
    summary["total_took_s"] = round(time.time() - t_total, 1)
    return summary
