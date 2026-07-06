"""数据源路由：按配置顺序尝试多个数据源，任一成功即返回。

支持：
- tencent   : 腾讯财经（A股/港股，国内最稳）⭐ 推荐首选
- sina      : 新浪财经（A股，国内备选）
- eastmoney : 东方财富（A股/港股，间歇可用）
- yahoo     : Yahoo Finance（海外兜底，A股/港股/美股，受限流影响）
- akshare   : 开源 SDK
- tushare   : Tushare Pro（需 token + 积分）
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List

from app.config import get_settings
from app.data import (
    akshare_client,
    eastmoney_client,
    sina_client,
    tencent_client,
    yahoo_client,
)
from app.data.tushare_client import TushareClient, TushareError

logger = logging.getLogger(__name__)


def fetch_daily(ts_code: str, market: str, start_date: str, end_date: str) -> tuple[List[Dict[str, Any]], str]:
    """按配置顺序尝试各数据源；返回 (rows, source_name)。"""
    settings = get_settings()
    sources = list(settings.data_sources) or ["tencent", "sina", "eastmoney", "yahoo", "akshare", "tushare"]

    last_err = None
    for src in sources:
        try:
            if src == "tencent":
                rows = tencent_client.fetch_kline(ts_code, market, start_date, end_date)
                if rows:
                    return rows, "tencent"
            elif src == "sina":
                rows = sina_client.fetch_kline(ts_code, market, start_date, end_date)
                if rows:
                    return rows, "sina"
            elif src == "eastmoney":
                rows = eastmoney_client.fetch_kline(ts_code, market, start_date, end_date)
                if rows:
                    return rows, "eastmoney"
            elif src == "yahoo":
                rows = yahoo_client.fetch_kline(ts_code, market, start_date, end_date)
                if rows:
                    return rows, "yahoo"
            elif src == "akshare":
                rows = akshare_client.auto_daily(ts_code, market, start_date, end_date)
                if rows:
                    return rows, "akshare"
            elif src == "tushare":
                if not settings.tushare_token:
                    continue
                cli = TushareClient(token=settings.tushare_token)
                rows = cli.auto_daily(ts_code, market, start_date, end_date)
                if rows:
                    return rows, "tushare"
        except (TushareError, Exception) as e:
            last_err = e
            logger.warning(f"data source [{src}] failed for {ts_code}: {e}")
            continue

    if last_err:
        raise RuntimeError(f"所有数据源均失败：{last_err}")
    return [], "none"
