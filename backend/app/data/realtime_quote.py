"""腾讯 qt.gtimg.cn 实时行情 / 基本面快照（A 股）。

接口：https://qt.gtimg.cn/q=sh600519,sh600036,...
返回（GBK 编码，~ 分隔）：
索引 → 含义（部分字段，仅列我们用到的）
0  : 1（市场代码）
1  : 名称
2  : 代码
3  : 现价
4  : 昨收
5  : 今开
30 : 涨跌幅
31 : 最高
32 : 最低
38 : 换手率
39 : 市盈率(动)
44 : 市净率
45 : 总市值（亿元）
46 : 流通市值（亿元）

字段索引来自常见公开整理，对每只标的从字符串切分后按位读取。
"""
from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

import pandas as pd
import requests

logger = logging.getLogger(__name__)

URL = "https://qt.gtimg.cn/q={symbols}"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://gu.qq.com/",
}

# --- 缓存：30 分钟有效 ---
_CACHE: Dict[str, Any] = {"df": None, "ts": 0}
_CACHE_TTL = 30 * 60


def _ts_to_qt_symbol(ts_code: str) -> Optional[str]:
    code, _, mk = ts_code.partition(".")
    mk = mk.upper()
    if mk == "SH":
        return f"sh{code}"
    if mk == "SZ":
        return f"sz{code}"
    return None


def _qt_to_ts_code(qt_symbol: str) -> str:
    """sh600519 -> 600519.SH"""
    if qt_symbol.startswith("sh"):
        return f"{qt_symbol[2:]}.SH"
    if qt_symbol.startswith("sz"):
        return f"{qt_symbol[2:]}.SZ"
    return qt_symbol


def _safe_float(v) -> Optional[float]:
    try:
        if v is None or str(v).strip() in ("", "-"):
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def fetch_quotes(ts_codes: List[str], chunk_size: int = 50, timeout: int = 15) -> pd.DataFrame:
    """批量拉取行情，返回 DataFrame（含 PE / PB / 市值 / 涨跌幅）。"""
    qt_syms: List[str] = []
    qt_to_ts: Dict[str, str] = {}
    for tc in ts_codes:
        qs = _ts_to_qt_symbol(tc)
        if qs:
            qt_syms.append(qs)
            qt_to_ts[qs] = tc
    if not qt_syms:
        return pd.DataFrame()

    rows: List[Dict[str, Any]] = []
    for i in range(0, len(qt_syms), chunk_size):
        chunk = qt_syms[i:i + chunk_size]
        url = URL.format(symbols=",".join(chunk))
        try:
            r = requests.get(url, headers=HEADERS, timeout=timeout)
            r.encoding = "gbk"
            text = r.text
        except Exception as e:
            logger.warning(f"qt.gtimg failed for chunk {i}: {e}")
            continue

        for line in text.split(";"):
            line = line.strip()
            if not line.startswith("v_"):
                continue
            # v_sh600519="1~贵州茅台~600519~..."
            try:
                _, body = line.split("=", 1)
                body = body.strip().strip('"')
                fields = body.split("~")
                if len(fields) < 47:
                    continue
                qt_symbol = "sh" + fields[2] if fields[0] == "1" else (
                    "sz" + fields[2] if fields[0] in ("51", "52") else None
                )
                if qt_symbol is None:
                    qt_symbol = line.split("=", 1)[0][2:]  # 从 v_xxx 取
                ts_code = qt_to_ts.get(qt_symbol) or _qt_to_ts_code(qt_symbol)
                rows.append({
                    "ts_code": ts_code,
                    "name": fields[1],
                    "close": _safe_float(fields[3]),
                    "pre_close": _safe_float(fields[4]),
                    "open": _safe_float(fields[5]),
                    "pct_chg": _safe_float(fields[32]) if len(fields) > 32 else None,
                    "high": _safe_float(fields[33]) if len(fields) > 33 else None,
                    "low": _safe_float(fields[34]) if len(fields) > 34 else None,
                    "turnover_rate": _safe_float(fields[38]) if len(fields) > 38 else None,
                    "pe": _safe_float(fields[39]) if len(fields) > 39 else None,
                    "pb": _safe_float(fields[46]) if len(fields) > 46 else None,
                    "total_mv": _safe_float(fields[45]) if len(fields) > 45 else None,  # 亿
                    "circ_mv": _safe_float(fields[44]) if len(fields) > 44 else None,   # 亿
                })
            except Exception:
                continue

    df = pd.DataFrame(rows)
    return df


def get_a_basic_snapshot(ts_codes: List[str]) -> pd.DataFrame:
    """带缓存：返回 ts_codes 的基本面快照。"""
    now = time.time()
    cached = _CACHE.get("df")
    if cached is not None and (now - _CACHE.get("ts", 0) < _CACHE_TTL):
        codes_set = set(ts_codes)
        sub = cached[cached["ts_code"].isin(codes_set)]
        if len(sub) >= len(codes_set) * 0.8:
            return sub

    df = fetch_quotes(ts_codes)
    _CACHE["df"] = df
    _CACHE["ts"] = now
    return df
