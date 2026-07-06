"""SQLite 行情存储实现。"""
from __future__ import annotations

import logging
import sqlite3
import time
from typing import Any, Dict, List, Optional

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import SessionLocal, engine
from app.store.base import MarketStore
from app.store.screen_sql import build_screen_sql

logger = logging.getLogger(__name__)


class SqliteMarketStore(MarketStore):
    backend = "sqlite"

    def __init__(self):
        self._engine = engine

    def _new_session(self) -> Session:
        return SessionLocal()

    # ---------- 健康检查 ----------
    def ping(self) -> Dict[str, Any]:
        t0 = time.time()
        try:
            with self._engine.connect() as c:
                v = c.execute(text("SELECT sqlite_version()")).scalar()
            return {
                "ok": True,
                "version": f"SQLite {v}",
                "latency_ms": int((time.time() - t0) * 1000),
                "message": "OK",
            }
        except Exception as e:
            return {"ok": False, "version": "", "latency_ms": -1, "message": str(e)}

    # ---------- 元数据 ----------
    def query_stock(self, ts_code: str) -> Optional[Dict[str, Any]]:
        with self._engine.connect() as c:
            r = c.execute(
                text("SELECT * FROM stocks WHERE ts_code=:t"), {"t": ts_code}
            ).mappings().first()
            return dict(r) if r else None

    def query_stocks(self, **kw) -> Dict[str, Any]:
        keyword = kw.get("keyword")
        page = max(1, int(kw.get("page", 1)))
        page_size = max(1, min(int(kw.get("page_size", 50)), 500))

        where: List[str] = []
        params: Dict[str, Any] = {}

        if keyword:
            where.append(
                "(LOWER(ts_code) LIKE :kw OR LOWER(symbol) LIKE :kw OR LOWER(name) LIKE :kw "
                "OR LOWER(pinyin) LIKE :kw OR LOWER(fullname) LIKE :kw)"
            )
            params["kw"] = f"%{keyword.strip().lower()}%"
        for col in ("industry", "area", "market_type", "exchange", "controller_type"):
            if kw.get(col):
                where.append(f"{col} = :{col}")
                params[col] = kw[col]
        if kw.get("is_delisted") is not None:
            where.append("COALESCE(is_delisted,0) = :d")
            params["d"] = 1 if kw["is_delisted"] else 0

        where_sql = " AND ".join(where) if where else "1=1"
        with self._engine.connect() as c:
            total = c.execute(text(f"SELECT COUNT(*) FROM stocks WHERE {where_sql}"), params).scalar()
            rows = c.execute(
                text(
                    f"SELECT * FROM stocks WHERE {where_sql} "
                    f"ORDER BY ts_code LIMIT :limit OFFSET :offset"
                ),
                {**params, "limit": page_size, "offset": (page - 1) * page_size},
            ).mappings().all()
        return {"total": total or 0, "items": [dict(r) for r in rows]}

    def stock_facets(self) -> Dict[str, Any]:
        def _grp(col: str) -> List[Dict[str, Any]]:
            with self._engine.connect() as c:
                rows = c.execute(text(
                    f"SELECT {col} AS name, COUNT(*) AS cnt FROM stocks "
                    f"WHERE {col} IS NOT NULL AND {col} <> '' GROUP BY {col} ORDER BY cnt DESC"
                )).all()
            return [{"name": r[0], "count": r[1]} for r in rows]

        with self._engine.connect() as c:
            total = c.execute(text("SELECT COUNT(*) FROM stocks")).scalar() or 0
            delisted = c.execute(text("SELECT COUNT(*) FROM stocks WHERE COALESCE(is_delisted,0)=1")).scalar() or 0

        return {
            "industries": _grp("industry")[:50],
            "areas": _grp("area"),
            "market_types": _grp("market_type"),
            "exchanges": _grp("exchange"),
            "controller_types": _grp("controller_type"),
            "total": total,
            "delisted_count": delisted,
        }

    # ---------- 行情 ----------
    def query_bars(self, ts_code, start_date=None, end_date=None, adj="qfq"):
        candidates = [adj] if adj != "auto" else ["qfq", "none", "hfq"]
        where = ["ts_code = :ts", "adj_type = :adj"]
        params: Dict[str, Any] = {"ts": ts_code}
        if start_date:
            params["sd"] = _norm_date(start_date)
            where.append("trade_date >= :sd")
        if end_date:
            params["ed"] = _norm_date(end_date)
            where.append("trade_date <= :ed")

        with self._engine.connect() as c:
            for a in candidates:
                params["adj"] = a
                rows = c.execute(
                    text(
                        "SELECT trade_date, adj_type, open, high, low, close, pre_close, "
                        "change AS change_, pct_chg, amplitude, turnover_rate, vol, amount "
                        "FROM daily_bars WHERE " + " AND ".join(where) + " ORDER BY trade_date"
                    ),
                    params,
                ).mappings().all()
                if rows:
                    return [
                        {**dict(r), "change": r["change_"]} for r in rows
                    ]
        return []

    def query_bars_df(self, ts_code, start_date=None, end_date=None, adj="qfq"):
        rows = self.query_bars(ts_code, start_date, end_date, adj)
        if not rows:
            return pd.DataFrame()
        df = pd.DataFrame(rows)
        df["trade_date"] = pd.to_datetime(df["trade_date"])
        return df.set_index("trade_date").sort_index()

    # ---------- 选股 ----------
    def run_screen(self, filters: Dict[str, Any]) -> Dict[str, Any]:
        sql, count_sql, params = build_screen_sql(filters, dialect="sqlite")
        t0 = time.time()
        with self._engine.connect() as c:
            rows = c.execute(text(sql), params).mappings().all()
            total = c.execute(text(count_sql), params).scalar() or 0
        return {
            "items": [dict(r) for r in rows],
            "count": len(rows),
            "total": total,
            "took_ms": int((time.time() - t0) * 1000),
        }

    # ---------- 写入 ----------
    def upsert_bars(self, rows: List[tuple], adj: str) -> int:
        if not rows:
            return 0
        with self._engine.begin() as c:
            c.execute(
                text(
                    "INSERT INTO daily_bars(ts_code, trade_date, adj_type, open, high, low, close, "
                    "pre_close, change, pct_chg, amplitude, turnover_rate, vol, amount) "
                    "VALUES(:ts, :td, :adj, :o, :h, :l, :c, :pc, :ch, :pct, :amp, :tr, :v, :a) "
                    "ON CONFLICT(ts_code, trade_date, adj_type) DO UPDATE SET "
                    "open=excluded.open, high=excluded.high, low=excluded.low, close=excluded.close, "
                    "pre_close=excluded.pre_close, change=excluded.change, pct_chg=excluded.pct_chg, "
                    "amplitude=excluded.amplitude, turnover_rate=excluded.turnover_rate, "
                    "vol=excluded.vol, amount=excluded.amount"
                ),
                [
                    {
                        "ts": r[0], "td": r[1], "adj": adj,
                        "o": r[2], "h": r[3], "l": r[4], "c": r[5], "pc": r[6],
                        "ch": r[7], "pct": r[8], "amp": r[9] if len(r) > 9 else None,
                        "tr": r[10] if len(r) > 10 else None,
                        "v": r[11] if len(r) > 11 else r[9] if len(r) > 9 else None,
                        "a": r[12] if len(r) > 12 else r[10] if len(r) > 10 else None,
                    }
                    for r in rows
                ],
            )
        return len(rows)

    def upsert_snapshots(self, rows: List[Dict[str, Any]]) -> int:
        if not rows:
            return 0
        with self._engine.begin() as c:
            c.execute(
                text(
                    "INSERT INTO stock_snapshots"
                    "(ts_code, name, close, pre_close, open, high, low, pct_chg, turnover_rate,"
                    " pe, pb, total_mv, circ_mv, snapshot_date, updated_at) "
                    "VALUES(:ts_code, :name, :close, :pre_close, :open, :high, :low, :pct_chg, :turnover_rate,"
                    " :pe, :pb, :total_mv, :circ_mv, :snapshot_date, datetime('now')) "
                    "ON CONFLICT(ts_code) DO UPDATE SET "
                    "name=excluded.name, close=excluded.close, pe=excluded.pe, pb=excluded.pb, "
                    "total_mv=excluded.total_mv, circ_mv=excluded.circ_mv, "
                    "pct_chg=excluded.pct_chg, turnover_rate=excluded.turnover_rate, "
                    "snapshot_date=excluded.snapshot_date, updated_at=datetime('now')"
                ),
                rows,
            )
        return len(rows)

    # ---------- 概览 ----------
    def stats(self) -> Dict[str, Any]:
        with self._engine.connect() as c:
            stocks = c.execute(text("SELECT COUNT(*) FROM stocks")).scalar() or 0
            bars = c.execute(text("SELECT COUNT(*) FROM daily_bars")).scalar() or 0
            factors = c.execute(text("SELECT COUNT(*) FROM daily_factors")).scalar() or 0
            snaps = c.execute(text("SELECT COUNT(*) FROM stock_snapshots")).scalar() or 0
            latest_bar = c.execute(text("SELECT MAX(trade_date) FROM daily_bars")).scalar()
            latest_factor = c.execute(text("SELECT MAX(trade_date) FROM daily_factors")).scalar()
            size = c.execute(text(
                "SELECT page_count*page_size FROM pragma_page_count(), pragma_page_size()"
            )).scalar() or 0
        return {
            "backend": "sqlite",
            "stocks_count": stocks,
            "bars_count": bars,
            "factors_count": factors,
            "snapshots_count": snaps,
            "latest_bar_date": str(latest_bar) if latest_bar else None,
            "latest_factor_date": str(latest_factor) if latest_factor else None,
            "size_mb": round(size / 1024 / 1024, 1),
        }


def _norm_date(s: str) -> str:
    s = str(s).replace("-", "")[:8]
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
