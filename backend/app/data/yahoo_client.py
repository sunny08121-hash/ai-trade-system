"""Yahoo Finance v8 chart API 客户端（公开，无需 token）。

接口：https://query1.finance.yahoo.com/v8/finance/chart/{symbol}
        ?period1={unix}&period2={unix}&interval=1d

Symbol 映射：
- A 股沪市：600519.SS（注意是 SS，不是 SH）
- A 股深市：000858.SZ
- ETF 同 A 股
- 港股：0700.HK（4 位数字，去掉前导 0；如 00700.HK → 0700.HK）

返回字段：timestamp + indicators.quote[0].open/high/low/close/volume
"""
from __future__ import annotations

import logging
import random
from datetime import datetime
from typing import Any, Dict, List

import requests

logger = logging.getLogger(__name__)

CHART_HOSTS = [
    "https://query1.finance.yahoo.com/v8/finance/chart",
    "https://query2.finance.yahoo.com/v8/finance/chart",
]

UA_POOL = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
]


def _to_yahoo_symbol(ts_code: str, market: str) -> str:
    """ts_code → Yahoo symbol"""
    code, _, mk = ts_code.partition(".")
    mk = mk.upper()
    if market == "HK" or mk == "HK":
        # Yahoo 港股是 4 位数字
        return f"{int(code):04d}.HK"
    if mk == "SH":
        return f"{code}.SS"
    if mk == "SZ":
        return f"{code}.SZ"
    # 兜底：6/5/9 开头算沪
    if code.startswith(("6", "5", "9")):
        return f"{code}.SS"
    return f"{code}.SZ"


def _to_unix(d: str) -> int:
    s = str(d).replace("-", "")[:8]
    return int(datetime.strptime(s, "%Y%m%d").timestamp())


def _headers() -> Dict[str, str]:
    return {
        "User-Agent": random.choice(UA_POOL),
        "Accept": "application/json,text/plain,*/*",
        "Referer": "https://finance.yahoo.com/",
    }


def fetch_kline(
    ts_code: str,
    market: str,
    start_date: str,
    end_date: str,
    timeout: int = 20,
) -> List[Dict[str, Any]]:
    """从 Yahoo Finance 拉日 K 线（自动复权 = adjclose）。"""
    symbol = _to_yahoo_symbol(ts_code, market)
    params = {
        "period1": _to_unix(start_date),
        # period2 + 86400 让 end_date 当天也包含
        "period2": _to_unix(end_date) + 86400,
        "interval": "1d",
        "includePrePost": "false",
        "events": "div,splits",
    }

    last_err = None
    for host in CHART_HOSTS:
        url = f"{host}/{symbol}"
        try:
            r = requests.get(url, params=params, headers=_headers(), timeout=timeout)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            last_err = e
            logger.warning(f"yahoo {url} failed for {ts_code}: {e}")
            continue

        chart = (data or {}).get("chart") or {}
        if chart.get("error"):
            logger.warning(f"yahoo error for {ts_code}: {chart['error']}")
            return []

        result = chart.get("result")
        if not result:
            return []

        node = result[0]
        ts_list: List[int] = node.get("timestamp") or []
        if not ts_list:
            return []
        quote = (node.get("indicators") or {}).get("quote", [{}])[0]
        adj_quote = (node.get("indicators") or {}).get("adjclose", [{}])[0] if node.get("indicators") else {}
        opens = quote.get("open") or []
        highs = quote.get("high") or []
        lows = quote.get("low") or []
        closes = quote.get("close") or []
        vols = quote.get("volume") or []
        adjcloses = adj_quote.get("adjclose") if isinstance(adj_quote, dict) else None

        rows: List[Dict[str, Any]] = []
        prev_close = None
        for i, ts in enumerate(ts_list):
            dt = datetime.fromtimestamp(ts)
            trade_date = dt.strftime("%Y%m%d")
            o = opens[i] if i < len(opens) else None
            h = highs[i] if i < len(highs) else None
            l = lows[i] if i < len(lows) else None
            c = closes[i] if i < len(closes) else None
            v = vols[i] if i < len(vols) else None
            ac = adjcloses[i] if adjcloses and i < len(adjcloses) else None
            # 优先使用复权后收盘价
            if ac is not None and c is not None and c > 0:
                ratio = ac / c
                o = o * ratio if o is not None else None
                h = h * ratio if h is not None else None
                l = l * ratio if l is not None else None
                c = ac
            if c is None:
                continue
            pct = None
            if prev_close not in (None, 0) and c is not None:
                pct = (c / prev_close - 1) * 100
            rows.append({
                "ts_code": ts_code,
                "trade_date": trade_date,
                "open": float(o) if o is not None else None,
                "high": float(h) if h is not None else None,
                "low": float(l) if l is not None else None,
                "close": float(c),
                "pre_close": float(prev_close) if prev_close is not None else None,
                "change": (float(c) - float(prev_close)) if prev_close is not None else None,
                "pct_chg": float(pct) if pct is not None else None,
                "vol": float(v) if v is not None else None,
                "amount": None,
            })
            prev_close = c
        return rows

    raise RuntimeError(f"yahoo 所有节点失败: {last_err}")
