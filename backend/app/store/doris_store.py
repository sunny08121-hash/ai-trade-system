"""Doris / StarRocks 行情存储实现。

通过 MySQL 协议（mysql.connector / pymysql）连接 Doris FE。
批量写入推荐用 Stream Load（HTTP），但小规模也可走 INSERT。

依赖：pip install pymysql requests
"""
from __future__ import annotations

import json
import logging
import re
import time
from contextlib import contextmanager
from typing import Any, Dict, List, Optional

import pandas as pd

from app.store.base import MarketStore
from app.store.screen_sql import build_screen_sql

logger = logging.getLogger(__name__)


# 占位符转换：':name' → '%(name)s'（兼容 PyMySQL/mysql.connector 的 dict-binding）
_PARAM_RE = re.compile(r":([A-Za-z_][A-Za-z0-9_]*)")


def _to_pymysql(sql: str) -> str:
    return _PARAM_RE.sub(r"%(\1)s", sql)


# Doris DDL（建表）。AGGREGATE 模型用于明细 + 唯一键 upsert（UNIQUE KEY 模型）。
DORIS_DDL = {
    "stocks": """
        CREATE TABLE IF NOT EXISTS stocks (
            ts_code VARCHAR(20) NOT NULL,
            symbol VARCHAR(16),
            name VARCHAR(64),
            fullname VARCHAR(256),
            enname VARCHAR(256),
            pinyin VARCHAR(32),
            area VARCHAR(64),
            industry VARCHAR(64),
            market_type VARCHAR(32),
            exchange VARCHAR(16),
            market VARCHAR(16),
            pool VARCHAR(32),
            list_date DATE,
            delist_date DATE,
            is_delisted TINYINT,
            actual_controller VARCHAR(128),
            controller_type VARCHAR(64),
            list_status VARCHAR(8),
            updated_at DATETIME
        )
        UNIQUE KEY(ts_code)
        DISTRIBUTED BY HASH(ts_code) BUCKETS 4
        PROPERTIES ("replication_num" = "1")
    """,
    "stock_snapshots": """
        CREATE TABLE IF NOT EXISTS stock_snapshots (
            ts_code VARCHAR(20) NOT NULL,
            name VARCHAR(64),
            close DOUBLE, pre_close DOUBLE, open DOUBLE, high DOUBLE, low DOUBLE,
            pct_chg DOUBLE, turnover_rate DOUBLE,
            pe DOUBLE, pb DOUBLE, total_mv DOUBLE, circ_mv DOUBLE,
            snapshot_date DATE,
            updated_at DATETIME
        )
        UNIQUE KEY(ts_code)
        DISTRIBUTED BY HASH(ts_code) BUCKETS 4
        PROPERTIES ("replication_num" = "1")
    """,
    "daily_bars": """
        CREATE TABLE IF NOT EXISTS daily_bars (
            ts_code VARCHAR(20) NOT NULL,
            trade_date DATE NOT NULL,
            adj_type VARCHAR(8) NOT NULL,
            open DOUBLE, high DOUBLE, low DOUBLE, close DOUBLE,
            pre_close DOUBLE, `change` DOUBLE, pct_chg DOUBLE,
            amplitude DOUBLE, turnover_rate DOUBLE,
            vol DOUBLE, amount DOUBLE
        )
        UNIQUE KEY(ts_code, trade_date, adj_type)
        PARTITION BY RANGE(trade_date) (
            PARTITION p_init VALUES [('1990-01-01'), ('2030-01-01'))
        )
        DISTRIBUTED BY HASH(ts_code) BUCKETS 8
        PROPERTIES ("replication_num" = "1")
    """,
    "daily_factors": """
        CREATE TABLE IF NOT EXISTS daily_factors (
            ts_code VARCHAR(20) NOT NULL,
            trade_date DATE NOT NULL,
            close DOUBLE, pct_chg DOUBLE, turnover_rate DOUBLE, amplitude DOUBLE,
            vol DOUBLE, amount DOUBLE,
            ma5 DOUBLE, ma10 DOUBLE, ma20 DOUBLE, ma60 DOUBLE, ma250 DOUBLE,
            ret_5d DOUBLE, ret_10d DOUBLE, ret_20d DOUBLE, ret_60d DOUBLE,
            ret_120d DOUBLE, ret_250d DOUBLE,
            high_60d DOUBLE, low_60d DOUBLE, high_250d DOUBLE, low_250d DOUBLE,
            drawdown_60d DOUBLE, drawdown_250d DOUBLE, pct_from_low_250d DOUBLE,
            vol_ratio_20d DOUBLE, avg_amount_20d DOUBLE, volatility_20d DOUBLE,
            consec_up INT, consec_down INT,
            above_ma20 TINYINT, above_ma60 TINYINT,
            golden_cross_ma5_20 TINYINT,
            new_high_60d TINYINT, new_low_60d TINYINT,
            new_high_250d TINYINT, new_low_250d TINYINT
        )
        UNIQUE KEY(ts_code, trade_date)
        PARTITION BY RANGE(trade_date) (
            PARTITION p_init VALUES [('1990-01-01'), ('2030-01-01'))
        )
        DISTRIBUTED BY HASH(ts_code) BUCKETS 8
        PROPERTIES ("replication_num" = "1")
    """,
}


class DorisMarketStore(MarketStore):
    backend = "doris"

    def __init__(
        self,
        host: str,
        port: int = 9030,            # FE MySQL 端口
        http_port: int = 8030,       # FE HTTP（StreamLoad）端口
        user: str = "root",
        password: str = "",
        database: str = "trade_assistant",
    ):
        try:
            import pymysql  # noqa: F401
            import requests  # noqa: F401
        except ImportError:
            raise RuntimeError(
                "Doris 后端需要 pip install pymysql requests"
            )
        self.host = host
        self.port = int(port)
        self.http_port = int(http_port)
        self.user = user
        self.password = password
        self.database = database

    # ---------- 连接管理 ----------
    @contextmanager
    def _conn(self, with_db: bool = True):
        import pymysql
        kw = dict(
            host=self.host, port=self.port, user=self.user, password=self.password,
            charset="utf8mb4", autocommit=True,
        )
        if with_db:
            kw["database"] = self.database
        c = pymysql.connect(**kw)
        try:
            yield c
        finally:
            c.close()

    # ---------- 健康检查 ----------
    def ping(self) -> Dict[str, Any]:
        t0 = time.time()
        try:
            with self._conn(with_db=False) as c:
                cur = c.cursor()
                cur.execute("SELECT VERSION()")
                v = cur.fetchone()[0]
            return {
                "ok": True,
                "version": f"Doris/MySQL {v}",
                "latency_ms": int((time.time() - t0) * 1000),
                "message": "OK",
            }
        except Exception as e:
            return {"ok": False, "version": "", "latency_ms": -1, "message": str(e)}

    # ---------- 初始化数据库与表 ----------
    def init_schema(self) -> Dict[str, Any]:
        msgs: List[str] = []
        with self._conn(with_db=False) as c:
            cur = c.cursor()
            cur.execute(f"CREATE DATABASE IF NOT EXISTS {self.database}")
            msgs.append(f"DB {self.database} ready")
        with self._conn() as c:
            cur = c.cursor()
            for name, ddl in DORIS_DDL.items():
                try:
                    cur.execute(ddl)
                    msgs.append(f"table {name} ready")
                except Exception as e:
                    msgs.append(f"table {name} FAIL: {e}")
        return {"ok": True, "messages": msgs}

    # ---------- 元数据查询 ----------
    def query_stock(self, ts_code: str) -> Optional[Dict[str, Any]]:
        with self._conn() as c:
            cur = c.cursor(_dict_cursor())
            cur.execute("SELECT * FROM stocks WHERE ts_code=%(t)s", {"t": ts_code})
            return cur.fetchone()

    def query_stocks(self, **kw) -> Dict[str, Any]:
        keyword = kw.get("keyword")
        page = max(1, int(kw.get("page", 1)))
        page_size = max(1, min(int(kw.get("page_size", 50)), 500))
        where: List[str] = []
        params: Dict[str, Any] = {}
        if keyword:
            where.append("(LOWER(ts_code) LIKE %(kw)s OR LOWER(name) LIKE %(kw)s "
                         "OR LOWER(pinyin) LIKE %(kw)s OR LOWER(fullname) LIKE %(kw)s)")
            params["kw"] = f"%{keyword.strip().lower()}%"
        for col in ("industry", "area", "market_type", "exchange", "controller_type"):
            if kw.get(col):
                where.append(f"{col} = %({col})s")
                params[col] = kw[col]
        if kw.get("is_delisted") is not None:
            where.append("COALESCE(is_delisted,0) = %(d)s")
            params["d"] = 1 if kw["is_delisted"] else 0
        ws = " AND ".join(where) if where else "1=1"
        with self._conn() as c:
            cur = c.cursor(_dict_cursor())
            cur.execute(f"SELECT COUNT(*) AS c FROM stocks WHERE {ws}", params)
            total = cur.fetchone()["c"]
            cur.execute(
                f"SELECT * FROM stocks WHERE {ws} ORDER BY ts_code "
                f"LIMIT {page_size} OFFSET {(page - 1) * page_size}",
                params,
            )
            items = cur.fetchall()
        return {"total": total, "items": items}

    def stock_facets(self) -> Dict[str, Any]:
        def _grp(col: str):
            with self._conn() as c:
                cur = c.cursor()
                cur.execute(
                    f"SELECT {col}, COUNT(*) FROM stocks "
                    f"WHERE {col} IS NOT NULL AND {col}<>'' GROUP BY {col} ORDER BY COUNT(*) DESC"
                )
                return [{"name": r[0], "count": r[1]} for r in cur.fetchall()]

        with self._conn() as c:
            cur = c.cursor()
            cur.execute("SELECT COUNT(*) FROM stocks"); total = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM stocks WHERE COALESCE(is_delisted,0)=1"); delisted = cur.fetchone()[0]
        return {
            "industries": _grp("industry")[:50],
            "areas": _grp("area"),
            "market_types": _grp("market_type"),
            "exchanges": _grp("exchange"),
            "controller_types": _grp("controller_type"),
            "total": total,
            "delisted_count": delisted,
        }

    # ---------- 行情查询 ----------
    def query_bars(self, ts_code, start_date=None, end_date=None, adj="qfq"):
        candidates = [adj] if adj != "auto" else ["qfq", "none", "hfq"]
        for a in candidates:
            sql = (
                "SELECT trade_date, adj_type, open, high, low, close, pre_close, "
                "`change`, pct_chg, amplitude, turnover_rate, vol, amount "
                "FROM daily_bars WHERE ts_code=%(ts)s AND adj_type=%(adj)s"
            )
            params: Dict[str, Any] = {"ts": ts_code, "adj": a}
            if start_date:
                sql += " AND trade_date>=%(sd)s"; params["sd"] = _norm_date(start_date)
            if end_date:
                sql += " AND trade_date<=%(ed)s"; params["ed"] = _norm_date(end_date)
            sql += " ORDER BY trade_date"
            with self._conn() as c:
                cur = c.cursor(_dict_cursor())
                cur.execute(sql, params)
                rows = cur.fetchall()
            if rows:
                return rows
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
        sql, count_sql, params = build_screen_sql(filters, dialect="doris")
        sql = _to_pymysql(sql)
        count_sql = _to_pymysql(count_sql)
        t0 = time.time()
        with self._conn() as c:
            cur = c.cursor(_dict_cursor())
            cur.execute(sql, params)
            items = cur.fetchall()
            cur.execute(count_sql, params)
            total = list(cur.fetchone().values())[0]
        return {
            "items": items,
            "count": len(items),
            "total": total,
            "took_ms": int((time.time() - t0) * 1000),
        }

    # ---------- 写入 ----------
    def upsert_bars(self, rows: List[tuple], adj: str) -> int:
        if not rows:
            return 0
        # 用 Stream Load 走 HTTP 高吞吐通道
        return self._stream_load("daily_bars", [
            {
                "ts_code": r[0], "trade_date": str(r[1]), "adj_type": adj,
                "open": r[2], "high": r[3], "low": r[4], "close": r[5],
                "pre_close": r[6], "change": r[7], "pct_chg": r[8],
                "amplitude": r[9] if len(r) > 9 else None,
                "turnover_rate": r[10] if len(r) > 10 else None,
                "vol": r[11] if len(r) > 11 else (r[9] if len(r) > 9 else None),
                "amount": r[12] if len(r) > 12 else (r[10] if len(r) > 10 else None),
            }
            for r in rows
        ])

    def upsert_snapshots(self, rows: List[Dict[str, Any]]) -> int:
        if not rows:
            return 0
        # 字段对齐
        norm = []
        for r in rows:
            norm.append({
                "ts_code": r.get("ts_code"),
                "name": r.get("name"),
                "close": r.get("close"), "pre_close": r.get("pre_close"),
                "open": r.get("open"), "high": r.get("high"), "low": r.get("low"),
                "pct_chg": r.get("pct_chg"), "turnover_rate": r.get("turnover_rate"),
                "pe": r.get("pe"), "pb": r.get("pb"),
                "total_mv": r.get("total_mv"), "circ_mv": r.get("circ_mv"),
                "snapshot_date": str(r.get("snapshot_date")) if r.get("snapshot_date") else None,
                "updated_at": str(r.get("updated_at")) if r.get("updated_at") else None,
            })
        return self._stream_load("stock_snapshots", norm)

    def _stream_load(self, table: str, rows: List[Dict[str, Any]]) -> int:
        """通过 Doris StreamLoad（HTTP）批量写入。

        FE 会 307 重定向到 BE：requests 跨端口会丢 auth，需要手动跟随。
        """
        import requests
        if not rows:
            return 0
        url = f"http://{self.host}:{self.http_port}/api/{self.database}/{table}/_stream_load"
        body = "\n".join(json.dumps(r, ensure_ascii=False, default=str) for r in rows)
        headers = {
            "Expect": "100-continue",
            "format": "json",
            "strip_outer_array": "false",
            "read_json_by_line": "true",
            "label": f"{table}_{int(time.time()*1000)}",
        }
        # 第一次请求，禁止自动重定向
        resp = requests.put(
            url,
            data=body.encode("utf-8"),
            headers=headers,
            auth=(self.user, self.password),
            timeout=300,
            allow_redirects=False,
        )
        # 如果是 307/302，则手动重新带 auth 跟随
        if resp.status_code in (301, 302, 303, 307, 308):
            redirect_url = resp.headers.get("Location") or resp.headers.get("location")
            if not redirect_url:
                raise RuntimeError(f"StreamLoad 重定向但缺少 Location 头：{resp.status_code} {resp.text[:200]}")
            resp = requests.put(
                redirect_url,
                data=body.encode("utf-8"),
                headers=headers,
                auth=(self.user, self.password),
                timeout=300,
                allow_redirects=False,
            )
        try:
            obj = resp.json()
        except Exception:
            raise RuntimeError(f"StreamLoad 非 JSON 响应：{resp.status_code} {resp.text[:300]}")
        if obj.get("Status") not in ("Success", "Publish Timeout"):
            raise RuntimeError(f"StreamLoad 失败：{obj.get('Status')} {obj.get('Message','')[:200]}")
        return int(obj.get("NumberLoadedRows", len(rows)))

    # ---------- 概览 ----------
    def stats(self) -> Dict[str, Any]:
        out = {"backend": "doris"}
        with self._conn() as c:
            cur = c.cursor()
            for tbl, key in [
                ("stocks", "stocks_count"),
                ("daily_bars", "bars_count"),
                ("daily_factors", "factors_count"),
                ("stock_snapshots", "snapshots_count"),
            ]:
                try:
                    cur.execute(f"SELECT COUNT(*) FROM {tbl}")
                    out[key] = cur.fetchone()[0]
                except Exception:
                    out[key] = 0
            try:
                cur.execute("SELECT MAX(trade_date) FROM daily_bars")
                v = cur.fetchone()[0]
                out["latest_bar_date"] = str(v) if v else None
            except Exception:
                out["latest_bar_date"] = None
            try:
                cur.execute("SELECT MAX(trade_date) FROM daily_factors")
                v = cur.fetchone()[0]
                out["latest_factor_date"] = str(v) if v else None
            except Exception:
                out["latest_factor_date"] = None
        out["size_mb"] = None
        return out


def _dict_cursor():
    """返回 dict 风格游标的 cursor 类。"""
    import pymysql.cursors
    return pymysql.cursors.DictCursor


def _norm_date(s: str) -> str:
    s = str(s).replace("-", "")[:8]
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
