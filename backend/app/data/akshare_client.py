"""AKShare 数据客户端：免 token，覆盖 A 股 / 港股 / ETF。"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def _to_ymd(d: str) -> str:
    """统一日期格式为 YYYYMMDD。"""
    return str(d).replace("-", "")


def _normalize_rows(df, ts_code: str) -> List[Dict[str, Any]]:
    """把 AKShare 的 DataFrame 转成与 Tushare 一致的字段。"""
    if df is None or df.empty:
        return []

    rename_map = {
        "日期": "trade_date", "date": "trade_date",
        "开盘": "open", "开盘价": "open",
        "最高": "high", "最高价": "high",
        "最低": "low", "最低价": "low",
        "收盘": "close", "收盘价": "close",
        "成交量": "vol",
        "成交额": "amount",
        "涨跌幅": "pct_chg",
        "涨跌额": "change",
    }
    df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})

    rows: List[Dict[str, Any]] = []
    for _, r in df.iterrows():
        td = r.get("trade_date")
        if td is None:
            continue
        td_str = str(td).replace("-", "")[:8]
        try:
            datetime.strptime(td_str, "%Y%m%d")
        except ValueError:
            continue
        row: Dict[str, Any] = {
            "ts_code": ts_code,
            "trade_date": td_str,
            "open": _safe_float(r.get("open")),
            "high": _safe_float(r.get("high")),
            "low": _safe_float(r.get("low")),
            "close": _safe_float(r.get("close")),
            "pre_close": None,
            "change": _safe_float(r.get("change")),
            "pct_chg": _safe_float(r.get("pct_chg")),
            "vol": _safe_float(r.get("vol")),
            "amount": _safe_float(r.get("amount")),
        }
        rows.append(row)
    # 按日期升序
    rows.sort(key=lambda x: x["trade_date"])
    # 用前一日 close 填充 pre_close
    prev = None
    for row in rows:
        row["pre_close"] = prev
        prev = row["close"]
    return rows


def _safe_float(v) -> Optional[float]:
    try:
        if v is None or str(v).strip() in {"", "-", "nan", "None"}:
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def _split_a_code(ts_code: str) -> tuple[str, str]:
    """600519.SH -> (600519, sh)"""
    code, _, market = ts_code.partition(".")
    return code, market.lower()


def _split_hk_code(ts_code: str) -> str:
    """00700.HK -> 00700"""
    code, _, _m = ts_code.partition(".")
    return code.zfill(5)


def fetch_a_stock_daily(ts_code: str, start_date: str, end_date: str) -> List[Dict[str, Any]]:
    """A 股个股日线（前复权，东财源）。"""
    import akshare as ak

    code, _market = _split_a_code(ts_code)
    df = ak.stock_zh_a_hist(
        symbol=code,
        period="daily",
        start_date=_to_ymd(start_date),
        end_date=_to_ymd(end_date),
        adjust="qfq",
    )
    return _normalize_rows(df, ts_code)


def fetch_a_etf_daily(ts_code: str, start_date: str, end_date: str) -> List[Dict[str, Any]]:
    """A 股 ETF 日线（东财源）。"""
    import akshare as ak

    code, _ = _split_a_code(ts_code)
    df = ak.fund_etf_hist_em(
        symbol=code,
        period="daily",
        start_date=_to_ymd(start_date),
        end_date=_to_ymd(end_date),
        adjust="qfq",
    )
    return _normalize_rows(df, ts_code)


def fetch_hk_stock_daily(ts_code: str, start_date: str, end_date: str) -> List[Dict[str, Any]]:
    """港股个股日线（东财源）。"""
    import akshare as ak

    code = _split_hk_code(ts_code)
    df = ak.stock_hk_hist(
        symbol=code,
        period="daily",
        start_date=_to_ymd(start_date),
        end_date=_to_ymd(end_date),
        adjust="qfq",
    )
    return _normalize_rows(df, ts_code)


def auto_daily(ts_code: str, market: str, start_date: str, end_date: str) -> List[Dict[str, Any]]:
    """根据 ts_code 与 market 自动路由到对应接口。"""
    if market == "HK":
        return fetch_hk_stock_daily(ts_code, start_date, end_date)

    code_prefix = ts_code.split(".")[0][:2]
    # ETF / LOF / 科创基金 / 封基 前缀
    if code_prefix in {"51", "15", "58", "56"}:
        return fetch_a_etf_daily(ts_code, start_date, end_date)
    return fetch_a_stock_daily(ts_code, start_date, end_date)


# ----------- 基本面（用于 Screener）-----------
_FUND_CACHE: Dict[str, Any] = {"a_stock_basic": None, "ts": 0}


def fetch_a_stock_basics():
    """A 股全市场实时快照：包含 PE / PB / 总市值 / 涨跌幅 等。

    返回 DataFrame，字段统一为：ts_code, name, close, pct_chg, pe, pb, total_mv（亿）, circ_mv（亿）, turnover_rate
    内置 30 分钟缓存，避免反复拉取。
    """
    import time
    import akshare as ak

    now = time.time()
    if _FUND_CACHE["a_stock_basic"] is not None and (now - _FUND_CACHE["ts"] < 1800):
        return _FUND_CACHE["a_stock_basic"]

    df = ak.stock_zh_a_spot_em()
    if df is None or df.empty:
        return None

    keep = {
        "代码": "code",
        "名称": "name",
        "最新价": "close",
        "涨跌幅": "pct_chg",
        "市盈率-动态": "pe",
        "市净率": "pb",
        "总市值": "total_mv",
        "流通市值": "circ_mv",
        "换手率": "turnover_rate",
    }
    cols = [c for c in keep if c in df.columns]
    df = df[cols].rename(columns={k: v for k, v in keep.items() if k in cols}).copy()

    def _to_ts_code(c: str) -> str:
        c = str(c).zfill(6)
        if c.startswith(("6", "9")):
            return f"{c}.SH"
        return f"{c}.SZ"

    df["ts_code"] = df["code"].astype(str).apply(_to_ts_code)
    # 万亿/亿统一成"亿"
    for col in ("total_mv", "circ_mv"):
        if col in df.columns:
            # 东财已是元，转成亿
            df[col] = (df[col].astype(float) / 1e8).round(2)

    _FUND_CACHE["a_stock_basic"] = df
    _FUND_CACHE["ts"] = now
    return df
