"""东方财富 K 线接口（无需 token，公开接口）。

要点（与 akshare 实现保持一致）：
- 必须带 `ut=7eea3edcaed734bea9cbfc24409ed989`
- fields1 字段串不能太长（用 f1..f6 即可）
- 多节点（push2his、33.push2his、63.push2his）轮询，提高稳定性
- UA 池随机选取
"""
from __future__ import annotations

import logging
import random
from typing import Any, Dict, List

import requests

logger = logging.getLogger(__name__)

KLINE_HOSTS = [
    "https://push2his.eastmoney.com/api/qt/stock/kline/get",
    "https://33.push2his.eastmoney.com/api/qt/stock/kline/get",
    "https://63.push2his.eastmoney.com/api/qt/stock/kline/get",
]

UT_TOKEN = "7eea3edcaed734bea9cbfc24409ed989"

UA_POOL = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
]


def _ymd(s: str) -> str:
    return str(s).replace("-", "")[:8]


def _to_secid(ts_code: str, market: str) -> str:
    """ts_code 例：600519.SH / 159915.SZ / 00700.HK"""
    code, _, mk = ts_code.partition(".")
    mk = mk.upper()
    if market == "HK" or mk == "HK":
        return f"116.{code.zfill(5)}"
    if mk == "SH":
        return f"1.{code}"
    if mk == "SZ":
        return f"0.{code}"
    if code.startswith(("6", "5", "9")):
        return f"1.{code}"
    return f"0.{code}"


def _headers() -> Dict[str, str]:
    return {
        "User-Agent": random.choice(UA_POOL),
        "Referer": "https://quote.eastmoney.com/",
        "Accept": "*/*",
    }


def fetch_kline(
    ts_code: str,
    market: str,
    start_date: str,
    end_date: str,
    klt: int = 101,
    fqt: int = 1,
    timeout: int = 15,
) -> List[Dict[str, Any]]:
    secid = _to_secid(ts_code, market)
    params = {
        "fields1": "f1,f2,f3,f4,f5,f6",
        "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
        "ut": UT_TOKEN,
        "klt": klt,
        "fqt": fqt,
        "secid": secid,
        "beg": _ymd(start_date),
        "end": _ymd(end_date),
        "lmt": 100000,
    }

    last_err = None
    for url in KLINE_HOSTS:
        try:
            r = requests.get(url, params=params, headers=_headers(), timeout=timeout)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            last_err = e
            logger.warning(f"eastmoney {url} failed for {ts_code}: {e}")
            continue

        if not data or not data.get("data") or not data["data"].get("klines"):
            return []

        rows: List[Dict[str, Any]] = []
        prev_close = None
        for line in data["data"]["klines"]:
            parts = line.split(",")
            if len(parts) < 7:
                continue
            try:
                trade_date = parts[0].replace("-", "")
                o = float(parts[1]); c = float(parts[2])
                h = float(parts[3]); l = float(parts[4])
                v = float(parts[5]) if parts[5] not in ("-", "") else None
                amt = float(parts[6]) if parts[6] not in ("-", "") else None
                pct = float(parts[8]) if len(parts) > 8 and parts[8] not in ("-", "") else None
                chg = float(parts[9]) if len(parts) > 9 and parts[9] not in ("-", "") else None
            except (ValueError, IndexError):
                continue
            rows.append({
                "ts_code": ts_code, "trade_date": trade_date,
                "open": o, "high": h, "low": l, "close": c,
                "pre_close": prev_close, "change": chg, "pct_chg": pct,
                "vol": v, "amount": amt,
            })
            prev_close = c
        return rows

    raise RuntimeError(f"eastmoney 所有节点失败: {last_err}")
