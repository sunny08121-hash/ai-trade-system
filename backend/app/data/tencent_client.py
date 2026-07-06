"""腾讯财经 K 线接口（公开，免 token，国内访问最稳定）。

接口：https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=<symbol>,day,<start>,<end>,<limit>,qfq

Symbol 规则：
- 沪市：sh{code}      （A 股 / ETF / 科创板）
- 深市：sz{code}      （A 股 / ETF / 创业板）
- 港股：hk{code}      （5 位数字，含前导 0）
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List

import requests

logger = logging.getLogger(__name__)

KLINE_URL = "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://gu.qq.com/",
    "Accept": "*/*",
}


def _ymd_dash(s: str) -> str:
    """YYYYMMDD → YYYY-MM-DD（腾讯接受带横线）。"""
    s = str(s).replace("-", "")[:8]
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}"


def _to_symbol(ts_code: str, market: str) -> str:
    code, _, mk = ts_code.partition(".")
    mk = mk.upper()
    if market == "HK" or mk == "HK":
        return f"hk{code.zfill(5)}"
    if mk == "SH":
        return f"sh{code}"
    if mk == "SZ":
        return f"sz{code}"
    if code.startswith(("6", "5", "9")):
        return f"sh{code}"
    return f"sz{code}"


def fetch_kline(
    ts_code: str,
    market: str,
    start_date: str,
    end_date: str,
    timeout: int = 15,
    limit: int = 800,
) -> List[Dict[str, Any]]:
    """从腾讯财经拉日 K 线（前复权）。"""
    symbol = _to_symbol(ts_code, market)
    param = f"{symbol},day,{_ymd_dash(start_date)},{_ymd_dash(end_date)},{limit},qfq"

    r = requests.get(
        KLINE_URL,
        params={"_var": "kline_dayqfq", "param": param},
        headers=HEADERS,
        timeout=timeout,
    )
    r.raise_for_status()
    text = r.text

    # 形如：kline_dayqfq={...}; 去掉变量名前缀
    m = re.match(r"^[^=]+=(.+)$", text.strip())
    body = m.group(1) if m else text
    body = body.rstrip(";")

    try:
        data = json.loads(body)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"腾讯接口返回非 JSON: {body[:200]}") from e

    if data.get("code") != 0:
        raise RuntimeError(f"腾讯接口错误: {data.get('msg')}")

    kdata = data.get("data", {}).get(symbol, {})
    # 优先 qfqday，没有则 day
    klines = kdata.get("qfqday") or kdata.get("day") or []
    if not klines:
        return []

    rows: List[Dict[str, Any]] = []
    prev_close = None
    for line in klines:
        # [date, open, close, high, low, volume, ...]
        if len(line) < 6:
            continue
        try:
            trade_date = str(line[0]).replace("-", "")
            o = float(line[1])
            c = float(line[2])
            h = float(line[3])
            l = float(line[4])
            v = float(line[5]) if line[5] not in ("", None) else None
        except (ValueError, TypeError):
            continue
        pct = ((c / prev_close - 1) * 100) if (prev_close not in (None, 0)) else None
        chg = (c - prev_close) if prev_close is not None else None
        rows.append({
            "ts_code": ts_code, "trade_date": trade_date,
            "open": o, "high": h, "low": l, "close": c,
            "pre_close": prev_close, "change": chg, "pct_chg": pct,
            "vol": v, "amount": None,
        })
        prev_close = c
    return rows
