"""指数成分股拉取：沪深 300 / 中证 500 / 上证 50 / 港股通 50。

数据源：AKShare 的 `index_stock_cons`（不走 push2his，稳定可用）

返回的 ts_code 自动加交易所后缀（.SH / .SZ）。
"""
from __future__ import annotations

import logging
from typing import Dict, List

logger = logging.getLogger(__name__)


def _to_ts_code(code: str) -> str:
    code = str(code).zfill(6)
    if code.startswith(("6", "9")):
        return f"{code}.SH"
    return f"{code}.SZ"


def fetch_index_cons(index_symbol: str) -> List[Dict[str, str]]:
    """拉取指数成分股。

    index_symbol：'000300' 沪深300 / '000905' 中证500 / '000016' 上证50 / '000852' 中证1000
    返回：[{ts_code, name}]
    """
    import akshare as ak

    df = ak.index_stock_cons(symbol=index_symbol)
    if df is None or df.empty:
        return []

    # 字段：品种代码 / 品种名称 / 纳入日期
    rows: List[Dict[str, str]] = []
    for _, r in df.iterrows():
        code = r.get("品种代码")
        name = r.get("品种名称")
        if not code or not name:
            continue
        rows.append({"ts_code": _to_ts_code(code), "name": str(name)})
    return rows


# 预置：常用的几个池配置
PRESET_INDEX_POOLS = {
    "hs300": {
        "name": "沪深 300（A 股大市值前 300）",
        "index": "000300",
        "industry_default": "沪深300",
    },
    "zz500": {
        "name": "中证 500（中市值代表）",
        "index": "000905",
        "industry_default": "中证500",
    },
    "sz50": {
        "name": "上证 50（最大蓝筹）",
        "index": "000016",
        "industry_default": "上证50",
    },
}
