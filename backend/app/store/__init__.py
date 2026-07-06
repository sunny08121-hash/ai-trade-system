"""行情存储层（双后端：SQLite / Doris）。

业务元数据（accounts/strategies/pipelines/...）始终在 SQLite。
本模块只管：stocks / stock_snapshots / daily_bars / daily_factors。
"""
from app.store.base import MarketStore
from app.store.factory import get_market_store, reset_market_store

__all__ = ["MarketStore", "get_market_store", "reset_market_store"]
