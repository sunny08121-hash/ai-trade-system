"""行情存储层接口。"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

import pandas as pd


class MarketStore(ABC):
    """行情存储抽象。SQLite 和 Doris 各自实现。

    所有 DataFrame 字段命名与 SQLite 表保持一致（避免到处转字段）。
    """

    backend: str = "abstract"

    # ---------- 健康检查 ----------
    @abstractmethod
    def ping(self) -> Dict[str, Any]:
        """{ok, version, latency_ms, message}"""

    # ---------- 元数据：stocks / snapshots / calendar ----------
    @abstractmethod
    def query_stock(self, ts_code: str) -> Optional[Dict[str, Any]]:
        """单只股票档案。"""

    @abstractmethod
    def query_stocks(
        self,
        keyword: Optional[str] = None,
        industry: Optional[str] = None,
        area: Optional[str] = None,
        market_type: Optional[str] = None,
        exchange: Optional[str] = None,
        controller_type: Optional[str] = None,
        is_delisted: Optional[bool] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> Dict[str, Any]:
        """{total, items}"""

    @abstractmethod
    def stock_facets(self) -> Dict[str, Any]:
        """{industries, areas, market_types, exchanges, controller_types, total, delisted_count}"""

    # ---------- 行情 ----------
    @abstractmethod
    def query_bars(
        self,
        ts_code: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        adj: str = "qfq",
    ) -> List[Dict[str, Any]]:
        """单只标的日线（YYYY-MM-DD 字符串日期）。"""

    @abstractmethod
    def query_bars_df(
        self,
        ts_code: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        adj: str = "qfq",
    ) -> pd.DataFrame:
        """带 DatetimeIndex 的 DataFrame（供回测 / 因子计算用）。"""

    # ---------- 选股核心 ----------
    @abstractmethod
    def run_screen(self, filters: Dict[str, Any]) -> Dict[str, Any]:
        """{items, count, total, took_ms}"""

    # ---------- 写入（导入数据 / 同步） ----------
    @abstractmethod
    def upsert_bars(self, rows: List[tuple], adj: str) -> int:
        """批量写入日线。rows 字段顺序：
        (ts_code, trade_date, open, high, low, close, pre_close,
         change, pct_chg, amplitude, turnover_rate, vol, amount)
        """

    @abstractmethod
    def upsert_snapshots(self, rows: List[Dict[str, Any]]) -> int:
        """批量更新实时快照。"""

    # ---------- 工具 ----------
    @abstractmethod
    def stats(self) -> Dict[str, Any]:
        """各表行数 / 大小 / 最新日期等概览。"""

    def close(self):
        pass
