"""新浪财经 K 线接口（A 股 / ETF；港股不支持完整历史）。

接口：https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData
   ?symbol=sh510300&scale=240&ma=no&datalen=1000
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any, Dict, List

import requests

logger = logging.getLogger(__name__)

URL = "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://finance.sina.com.cn/",
}


def _to_symbol(ts_code: str) -> str:
    code, _, mk = ts_code.partition(".")
    mk = mk.upper()
    if mk == "SH":
        return f"sh{code}"
    if mk == "SZ":
        return f"sz{code}"
    return f"sh{code}" if code.startswith(("6", "5", "9")) else f"sz{code}"


def fetch_kline(
    ts_code: str,
    market: str,
    start_date: str,
    end_date: str,
    timeout: int = 15,
    datalen: int = 1023,
) -> List[Dict[str, Any]]:
    if market == "HK":
        return []  # 新浪 HK 历史不全

    symbol = _to_symbol(ts_code)
    r = requests.get(
        URL,
        params={"symbol": symbol, "scale": 240, "ma": "no", "datalen": datalen},
        headers=HEADERS,
        timeout=timeout,
    )
    r.raise_for_status()
    text = r.text.strip()
    # 新浪有时返回 var data="..."，处理一下
    if text.startswith("var "):
        eq = text.find("=")
        text = text[eq + 1:].rstrip(";").strip().strip('"')

    try:
        items = json.loads(text)
    except json.JSONDecodeError:
        return []
    if not isinstance(items, list) or not items:
        return []

    sd = str(start_date).replace("-", "")[:8]
    ed = str(end_date).replace("-", "")[:8]

    rows: List[Dict[str, Any]] = []
    prev_close = None
    for it in items:
        d = str(it.get("day", "")).replace("-", "")
        if not d or d < sd or d > ed:
            continue
        try:
            o = float(it["open"])
            c = float(it["close"])
            h = float(it["high"])
            l = float(it["low"])
            v = float(it["volume"]) if it.get("volume") else None
        except (KeyError, ValueError, TypeError):
            continue
        pct = ((c / prev_close - 1) * 100) if (prev_close not in (None, 0)) else None
        chg = (c - prev_close) if prev_close is not None else None
        rows.append({
            "ts_code": ts_code, "trade_date": d,
            "open": o, "high": h, "low": l, "close": c,
            "pre_close": prev_close, "change": chg, "pct_chg": pct,
            "vol": v, "amount": None,
        })
        prev_close = c
    return rows
