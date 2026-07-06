"""Tushare Pro HTTP API 简易封装。

Tushare HTTP API 文档：https://tushare.pro/document/2

POST https://api.tushare.pro
{
  "api_name": "daily",
  "token": "...",
  "params": {"ts_code": "600519.SH", "start_date": "20240101", "end_date": "20241231"},
  "fields": "ts_code,trade_date,open,high,low,close,..."
}
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import requests

logger = logging.getLogger(__name__)

TUSHARE_HTTP = "https://api.tushare.pro"


class TushareError(Exception):
    pass


class TushareClient:
    def __init__(self, token: str, timeout: int = 30):
        if not token:
            raise TushareError("TUSHARE_TOKEN 未配置")
        self.token = token
        self.timeout = timeout

    def _post(self, api_name: str, params: Dict[str, Any], fields: Optional[str] = None) -> List[Dict[str, Any]]:
        payload = {
            "api_name": api_name,
            "token": self.token,
            "params": params,
            "fields": fields or "",
        }
        try:
            resp = requests.post(TUSHARE_HTTP, json=payload, timeout=self.timeout)
            resp.raise_for_status()
        except requests.RequestException as e:
            raise TushareError(f"Tushare 请求失败: {e}") from e

        data = resp.json()
        if data.get("code") != 0:
            raise TushareError(f"Tushare 返回错误[{data.get('code')}]: {data.get('msg')}")

        d = data.get("data") or {}
        cols: List[str] = d.get("fields") or []
        items: List[List[Any]] = d.get("items") or []
        return [dict(zip(cols, row)) for row in items]

    # ---------- 行情 ----------
    def daily(self, ts_code: str, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """A 股日线（不复权）。"""
        return self._post(
            "daily",
            {"ts_code": ts_code, "start_date": start_date, "end_date": end_date},
            fields="ts_code,trade_date,open,high,low,close,pre_close,change,pct_chg,vol,amount",
        )

    def fund_daily(self, ts_code: str, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """场内基金（ETF/LOF）日线。"""
        return self._post(
            "fund_daily",
            {"ts_code": ts_code, "start_date": start_date, "end_date": end_date},
            fields="ts_code,trade_date,open,high,low,close,pre_close,change,pct_chg,vol,amount",
        )

    def hk_daily(self, ts_code: str, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """港股日线（需要权限）。"""
        return self._post(
            "hk_daily",
            {"ts_code": ts_code, "start_date": start_date, "end_date": end_date},
            fields="ts_code,trade_date,open,high,low,close,pre_close,change,pct_chg,vol,amount",
        )

    def auto_daily(self, ts_code: str, market: str, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """根据 market 选择正确的接口。

        - HK 个股 -> hk_daily
        - A 股 ETF（159xxx.SZ/5xxxxx.SH 中以 5/15 开头的基金代码）-> fund_daily
        - 其他 A 股 -> daily
        """
        if market == "HK":
            return self.hk_daily(ts_code, start_date, end_date)

        # 简易判断 ETF：A 股代码前两位是 51/15/58/56（场内 ETF/LOF/科创/封基）
        code_prefix = ts_code.split(".")[0][:2]
        if code_prefix in {"51", "15", "58", "56"}:
            return self.fund_daily(ts_code, start_date, end_date)

        return self.daily(ts_code, start_date, end_date)
