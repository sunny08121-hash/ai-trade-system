"""数据服务：股票池入库、行情同步、查询。"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import List, Optional, Tuple

import pandas as pd
from sqlalchemy.orm import Session

from app.config import get_settings
from app.data import pools as pool_module
from app.data import source_router
from app.data.tushare_client import TushareClient, TushareError
from app.models import DailyBar, Stock

logger = logging.getLogger(__name__)


def get_client() -> TushareClient:
    return TushareClient(token=get_settings().tushare_token)


def upsert_stock_pool(db: Session) -> int:
    """把内置股票池写入 stocks 表（如已存在则更新）。返回总条目数。

    同一 ts_code 在多个池里只入库一次，pool 字段记录首次出现的池。
    """
    total = 0
    seen: set[str] = set()
    for pool_code, pool in pool_module.POOLS.items():
        for item in pool["items"]:
            ts_code = item["ts_code"]
            if ts_code in seen:
                continue
            seen.add(ts_code)
            stock = db.query(Stock).filter(Stock.ts_code == ts_code).first()
            if stock is None:
                stock = Stock(
                    ts_code=ts_code,
                    name=item["name"],
                    market=item["market"],
                    pool=pool_code,
                    industry=item.get("industry"),
                )
                db.add(stock)
            else:
                stock.name = item["name"]
                stock.market = item["market"]
                if not stock.pool:
                    stock.pool = pool_code
                stock.industry = item.get("industry")
            total += 1
    db.commit()
    return total


def _normalize_date(d: str | date | datetime) -> date:
    if isinstance(d, date) and not isinstance(d, datetime):
        return d
    if isinstance(d, datetime):
        return d.date()
    s = str(d).replace("-", "")
    return datetime.strptime(s, "%Y%m%d").date()


def sync_one(
    db: Session,
    ts_code: str,
    market: str,
    start_date: str,
    end_date: str,
    client: Optional[TushareClient] = None,
) -> Tuple[bool, int, str]:
    """同步单只标的的日线。多数据源 fallback。返回 (success, rows, message)。"""
    try:
        rows, source = source_router.fetch_daily(ts_code, market, start_date, end_date)
    except Exception as e:
        return False, 0, str(e)

    if not rows:
        return True, 0, "无数据"

    n = 0
    for r in rows:
        try:
            trade_date = _normalize_date(r.get("trade_date"))
        except Exception:
            continue

        bar = (
            db.query(DailyBar)
            .filter(DailyBar.ts_code == ts_code, DailyBar.trade_date == trade_date)
            .first()
        )
        if bar is None:
            bar = DailyBar(ts_code=ts_code, trade_date=trade_date)
            db.add(bar)

        bar.open = r.get("open")
        bar.high = r.get("high")
        bar.low = r.get("low")
        bar.close = r.get("close")
        bar.pre_close = r.get("pre_close")
        bar.change = r.get("change")
        bar.pct_chg = r.get("pct_chg")
        bar.vol = r.get("vol")
        bar.amount = r.get("amount")
        n += 1

    db.commit()
    return True, n, f"OK ({source})"


def sync_pool(
    db: Session,
    pool_code: Optional[str],
    ts_codes: Optional[List[str]],
    start_date: Optional[str],
    end_date: Optional[str],
):
    """同步指定池或指定标的。"""
    end_date = end_date or datetime.now().strftime("%Y%m%d")
    start_date = start_date or (datetime.now() - timedelta(days=365 * 3)).strftime("%Y%m%d")

    upsert_stock_pool(db)

    targets: List[pool_module.StockItem] = []
    if ts_codes:
        for code in ts_codes:
            item = pool_module.find_item(code)
            if item:
                targets.append(item)
    elif pool_code:
        pool = pool_module.get_pool(pool_code)
        targets = list(pool["items"])
    else:
        targets = pool_module.all_items_unique()

    cli = None
    success, failed = 0, 0
    failed_list: List[str] = []

    for item in targets:
        ok, n, msg = sync_one(db, item["ts_code"], item["market"], start_date, end_date, cli)
        if ok:
            success += 1
            logger.info(f"sync {item['ts_code']} ({item['name']}) -> {n} rows")
        else:
            failed += 1
            failed_list.append(f"{item['ts_code']}({msg})")
            logger.warning(f"sync {item['ts_code']} failed: {msg}")

    return {
        "total_codes": len(targets),
        "success_codes": success,
        "failed_codes": failed,
        "failed_list": failed_list,
    }


def query_bars(
    db: Session,
    ts_code: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    adj_type: Optional[str] = "qfq",
) -> List[DailyBar]:
    """查询日线。

    V0.5+：daily_bars 表对每个 (ts_code, trade_date) 存了多种复权类型（none/qfq/hfq）。
    必须按 adj_type 过滤，否则同一天会出现多行，下游 DataFrame 会破坏唯一性。
    默认走前复权（qfq）；若库内无该复权类型则自动回退到 none。
    """
    q = db.query(DailyBar).filter(DailyBar.ts_code == ts_code)
    if adj_type:
        q = q.filter(DailyBar.adj_type == adj_type)
    if start_date:
        q = q.filter(DailyBar.trade_date >= _normalize_date(start_date))
    if end_date:
        q = q.filter(DailyBar.trade_date <= _normalize_date(end_date))
    rows = q.order_by(DailyBar.trade_date.asc()).all()
    if rows or adj_type == "none" or adj_type is None:
        return rows
    # 回退：当前 adj_type 没数据时，尝试 none
    return query_bars(db, ts_code, start_date, end_date, adj_type="none")


def query_bars_df(
    db: Session,
    ts_code: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    adj_type: Optional[str] = "qfq",
) -> pd.DataFrame:
    bars = query_bars(db, ts_code, start_date, end_date, adj_type=adj_type)
    if not bars:
        return pd.DataFrame()
    df = pd.DataFrame(
        [
            {
                "trade_date": b.trade_date,
                "open": b.open,
                "high": b.high,
                "low": b.low,
                "close": b.close,
                "pre_close": b.pre_close,
                "pct_chg": b.pct_chg,
                "vol": b.vol,
                "amount": b.amount,
            }
            for b in bars
        ]
    )
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    df = df.set_index("trade_date").sort_index()
    # 双保险：万一上游传入了未过滤的数据，再次按 index 去重（保留最后一条）
    df = df[~df.index.duplicated(keep="last")]
    return df
