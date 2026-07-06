"""离线数据导入脚本（V0.5 全字段版）。

支持导入：
  1. 股票列表.csv      → stocks（13 字段全量）
  2. 交易日历.csv      → trade_calendar
  3. daily*.zip        → daily_bars（含 振幅/换手率/复权类型）
  4. weekly*.zip       → weekly_bars
  5. monthly*.zip      → monthly_bars
  6. 退市股票/*        → delisted_stocks

用法：
  cd backend && source .venv/bin/activate
  # 1) 元数据（先做）
  python scripts/import_offline.py meta --data-dir ../data
  # 2) 日线（默认前复权，2020 起）
  python scripts/import_offline.py bars --kind daily --adj qfq --zip ../data/daily_qfq.zip --start 20200101
  # 3) 周线
  python scripts/import_offline.py bars --kind weekly --adj qfq --zip ../data/weekly_qfq.zip --start 20200101
  # 4) 月线
  python scripts/import_offline.py bars --kind monthly --adj qfq --zip ../data/monthly_qfq.zip --start 20200101
  # 5) 退市股
  python scripts/import_offline.py delisted --data-dir ../data
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sqlite3
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# -------------------- 公共工具 --------------------

def to_ts_code(code: str) -> str:
    code = str(code).strip().zfill(6)
    if code.startswith(("6", "9")):
        return f"{code}.SH"
    if code.startswith(("4", "8")):
        return f"{code}.BJ"
    return f"{code}.SZ"


def normalize_date(s: str) -> str | None:
    """'1991-04-03' / '19910403' → '1991-04-03'，无效返回 None。"""
    if not s:
        return None
    s = str(s).strip().replace("/", "-")
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    if len(s) == 10 and s[4] == "-" and s[7] == "-":
        return s
    return None


def open_db(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        PRAGMA journal_mode=WAL;
        PRAGMA synchronous=OFF;
        PRAGMA cache_size=-300000;
        PRAGMA temp_store=MEMORY;
        PRAGMA mmap_size=536870912;
        """
    )
    return conn


def ensure_db_ready(db_path: Path):
    """确保 ORM 模型对应的所有表 + 新字段就绪。"""
    from app.database import init_db
    init_db()


# -------------------- 元数据导入 --------------------

def import_stock_list(conn: sqlite3.Connection, csv_path: Path):
    cur = conn.cursor()
    if not csv_path.exists():
        print(f"⚠️  {csv_path} 不存在，跳过股票列表导入")
        return 0
    with csv_path.open("r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        n = 0
        for row in reader:
            ts = (row.get("TS代码") or "").strip()
            symbol = (row.get("股票代码") or "").strip()
            if not ts:
                ts = to_ts_code(symbol) if symbol else None
            if not ts:
                continue
            list_date = normalize_date(row.get("上市日期"))
            cur.execute(
                """
                INSERT INTO stocks
                  (ts_code, symbol, name, fullname, enname, pinyin, area, industry,
                   market_type, exchange, market, pool, list_date, is_delisted,
                   actual_controller, controller_type, list_status, updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(ts_code) DO UPDATE SET
                  symbol = excluded.symbol,
                  name = excluded.name,
                  fullname = COALESCE(excluded.fullname, stocks.fullname),
                  enname = COALESCE(excluded.enname, stocks.enname),
                  pinyin = COALESCE(excluded.pinyin, stocks.pinyin),
                  area = COALESCE(excluded.area, stocks.area),
                  industry = COALESCE(excluded.industry, stocks.industry),
                  market_type = COALESCE(excluded.market_type, stocks.market_type),
                  exchange = COALESCE(excluded.exchange, stocks.exchange),
                  list_date = COALESCE(excluded.list_date, stocks.list_date),
                  actual_controller = COALESCE(excluded.actual_controller, stocks.actual_controller),
                  controller_type = COALESCE(excluded.controller_type, stocks.controller_type),
                  updated_at = excluded.updated_at
                """,
                (
                    ts,
                    symbol or ts.split(".")[0],
                    (row.get("股票名称") or "").strip() or ts,
                    (row.get("股票全称") or "").strip() or None,
                    (row.get("英文全称") or "").strip() or None,
                    (row.get("拼音缩写") or "").strip() or None,
                    (row.get("地域") or "").strip() or None,
                    (row.get("所属行业") or "").strip() or None,
                    (row.get("市场类型") or "").strip() or None,
                    (row.get("交易所代码") or "").strip() or None,
                    "A",
                    "all_a",
                    list_date,
                    0,
                    (row.get("实控人名称") or "").strip() or None,
                    (row.get("实控人企业性质") or "").strip() or None,
                    "L",
                    datetime.utcnow().isoformat(),
                ),
            )
            n += 1
            if n % 1000 == 0:
                conn.commit()
        conn.commit()
    print(f"✅ 股票列表：{n} 行已 upsert")
    return n


def import_trade_calendar(conn: sqlite3.Connection, csv_path: Path):
    cur = conn.cursor()
    if not csv_path.exists():
        print(f"⚠️  {csv_path} 不存在，跳过交易日历")
        return 0
    with csv_path.open("r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows = []
        for r in reader:
            ex = (r.get("交易所") or "").strip()
            cal_d = normalize_date(r.get("日期"))
            if not ex or not cal_d:
                continue
            is_open = 1 if (r.get("是否交易") or "").strip() == "交易" else 0
            pre = normalize_date(r.get("上一个交易日"))
            rows.append((ex, cal_d, is_open, pre))
        cur.executemany(
            """
            INSERT INTO trade_calendar(exchange, cal_date, is_open, pretrade_date)
            VALUES(?,?,?,?)
            ON CONFLICT(exchange, cal_date) DO UPDATE SET
              is_open = excluded.is_open,
              pretrade_date = excluded.pretrade_date
            """,
            rows,
        )
        conn.commit()
    print(f"✅ 交易日历：{len(rows)} 行已 upsert")
    return len(rows)


# -------------------- K 线导入 --------------------

def parse_kline_filename(filename: str, kind: str, adj: str) -> str | None:
    """600519_daily.csv / 600519_daily_qfq.csv / 600519_weekly.csv → 600519.SH"""
    base = filename.split("/")[-1].split(".")[0]   # 600519_daily_qfq
    code = base.split("_")[0]
    if not code.isdigit() or len(code) != 6:
        return None
    return to_ts_code(code)


def parse_kline_csv(text: str, ts_code: str, adj_type: str, start_date: str | None) -> list[tuple]:
    """统一解析 daily/weekly/monthly 12 字段 CSV。"""
    if text.startswith("\ufeff"):
        text = text[1:]
    rows: list[tuple] = []
    reader = csv.DictReader(io.StringIO(text))
    prev_close = None
    for r in reader:
        d = normalize_date(r.get("日期"))
        if not d:
            continue
        if start_date:
            d_compact = d.replace("-", "")
            if d_compact < start_date:
                prev_close = _safe_float(r.get("收盘"))
                continue
        try:
            o = float(r["开盘"]); c = float(r["收盘"])
            h = float(r["最高"]); l = float(r["最低"])
        except (TypeError, ValueError, KeyError):
            continue
        rows.append(
            (
                ts_code, d, adj_type,
                o, h, l, c,
                prev_close,
                _safe_float(r.get("涨跌额")),
                _safe_float(r.get("涨跌幅")),
                _safe_float(r.get("振幅")),
                _safe_float(r.get("换手率")),
                _safe_float(r.get("成交量")),
                _safe_float(r.get("成交额")),
            )
        )
        prev_close = c
    return rows


def _safe_float(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def import_bars(
    conn: sqlite3.Connection,
    zip_path: Path,
    kind: str,           # daily / weekly / monthly
    adj: str,            # none / qfq / hfq
    start_date: str | None,
    limit: int = 0,
    skip_existing: bool = False,
):
    table = {"daily": "daily_bars", "weekly": "weekly_bars", "monthly": "monthly_bars"}[kind]
    cur = conn.cursor()

    existing_codes: dict[str, int] = {}
    if skip_existing:
        cur.execute(f"SELECT ts_code, COUNT(*) FROM {table} WHERE adj_type=? GROUP BY ts_code", (adj,))
        existing_codes = dict(cur.fetchall())
        print(f"已存在 {table} adj={adj}：{len(existing_codes)} 只")

    # 已知 stocks 列表（不再写入 stocks，meta 命令已经全量导入；仅当未有元数据时才补 stub）
    cur.execute("SELECT ts_code FROM stocks")
    existing_stocks = {r[0] for r in cur.fetchall()}

    insert_sql = (
        f"INSERT INTO {table}"
        "(ts_code, trade_date, adj_type, open, high, low, close, pre_close,"
        " change, pct_chg, amplitude, turnover_rate, vol, amount)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
        " ON CONFLICT(ts_code, trade_date, adj_type) DO UPDATE SET"
        "  open=excluded.open, high=excluded.high, low=excluded.low, close=excluded.close,"
        "  pre_close=excluded.pre_close, change=excluded.change, pct_chg=excluded.pct_chg,"
        "  amplitude=excluded.amplitude, turnover_rate=excluded.turnover_rate,"
        "  vol=excluded.vol, amount=excluded.amount"
    )

    t0 = time.time()
    inserted_codes = 0
    inserted_rows = 0
    skipped = 0
    failed = 0

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = sorted(n for n in zf.namelist() if n.endswith(".csv"))
        if limit > 0:
            names = names[:limit]
        total = len(names)
        print(f"📂 {zip_path.name}：{total} 个 CSV，导入到 {table}（adj={adj}）...")

        for i, name in enumerate(names, 1):
            ts_code = parse_kline_filename(name, kind, adj)
            if not ts_code:
                continue
            if skip_existing and existing_codes.get(ts_code, 0) >= 100:
                skipped += 1
                continue
            try:
                with zf.open(name) as fh:
                    text = fh.read().decode("utf-8", errors="ignore")
                rows = parse_kline_csv(text, ts_code, adj, start_date)
            except Exception as e:
                failed += 1
                if failed <= 10:
                    print(f"  ❌ {ts_code}: {e}")
                continue
            if not rows:
                continue

            # 兜底：stocks 不存在则插一条最小记录（meta 阶段没跑过的场景）
            if ts_code not in existing_stocks:
                cur.execute(
                    "INSERT OR IGNORE INTO stocks(ts_code, symbol, name, market, pool, list_status, updated_at)"
                    " VALUES(?,?,?,?,?,?,?)",
                    (ts_code, ts_code.split(".")[0], ts_code, "A", "all_a", "L", datetime.utcnow().isoformat()),
                )
                existing_stocks.add(ts_code)

            cur.executemany(insert_sql, rows)
            inserted_codes += 1
            inserted_rows += len(rows)

            if i % 100 == 0:
                conn.commit()
                eta = (time.time() - t0) / i * (total - i)
                print(f"  [{i}/{total}] {ts_code} +{len(rows)}  累计 {inserted_codes}只/{inserted_rows}行  "
                      f"用时 {time.time()-t0:.1f}s  ETA {eta:.0f}s")
        conn.commit()

    print(f"✅ {table} adj={adj}：{inserted_codes} 只 / {inserted_rows} 行，跳过 {skipped}，失败 {failed}，"
          f"耗时 {time.time()-t0:.1f}s")


# -------------------- 退市股票 --------------------

def import_delisted(conn: sqlite3.Connection, data_dir: Path):
    cur = conn.cursor()
    delist_dir = data_dir / "退市股票"
    if not delist_dir.exists():
        print(f"⚠️  {delist_dir} 不存在，跳过退市股")
        return 0

    n = 0
    # 1) 单文件 CSV
    for csvf in delist_dir.glob("*.csv"):
        with csvf.open("r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                ts = (row.get("TS代码") or "").strip()
                symbol = (row.get("股票代码") or "").strip()
                if not ts:
                    ts = to_ts_code(symbol) if symbol else None
                if not ts:
                    continue
                cur.execute(
                    """
                    INSERT INTO delisted_stocks(ts_code, symbol, name, list_date, delist_date, delist_reason, industry, extra_json)
                    VALUES(?,?,?,?,?,?,?,?)
                    ON CONFLICT(ts_code) DO UPDATE SET
                      name=excluded.name, list_date=excluded.list_date,
                      delist_date=excluded.delist_date, delist_reason=excluded.delist_reason,
                      industry=excluded.industry, extra_json=excluded.extra_json
                    """,
                    (
                        ts, symbol or ts.split(".")[0],
                        (row.get("股票名称") or "").strip() or None,
                        normalize_date(row.get("上市日期")),
                        normalize_date(row.get("退市日期") or row.get("摘牌日期")),
                        (row.get("退市原因") or "").strip() or None,
                        (row.get("所属行业") or "").strip() or None,
                        json.dumps(row, ensure_ascii=False),
                    ),
                )
                # 同步 stocks.is_delisted
                cur.execute(
                    "UPDATE stocks SET is_delisted=1, list_status='D', delist_date=? WHERE ts_code=?",
                    (normalize_date(row.get("退市日期") or row.get("摘牌日期")), ts),
                )
                n += 1
        conn.commit()
    print(f"✅ 退市股：{n} 行已 upsert")
    return n


# -------------------- CLI --------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="trade_assistant.db")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_meta = sub.add_parser("meta", help="导入股票列表 + 交易日历")
    p_meta.add_argument("--data-dir", required=True)

    p_bars = sub.add_parser("bars", help="导入 K 线（daily/weekly/monthly）")
    p_bars.add_argument("--kind", choices=["daily", "weekly", "monthly"], required=True)
    p_bars.add_argument("--adj", choices=["none", "qfq", "hfq"], required=True)
    p_bars.add_argument("--zip", required=True)
    p_bars.add_argument("--start", default="20200101")
    p_bars.add_argument("--limit", type=int, default=0)
    p_bars.add_argument("--skip-existing", action="store_true")

    p_del = sub.add_parser("delisted", help="导入退市股票档案")
    p_del.add_argument("--data-dir", required=True)

    args = ap.parse_args()

    db_path = Path(args.db).resolve()
    ensure_db_ready(db_path)
    conn = open_db(db_path)
    try:
        if args.cmd == "meta":
            d = Path(args.data_dir).resolve()
            import_stock_list(conn, d / "股票列表.csv")
            import_trade_calendar(conn, d / "交易日历.csv")
        elif args.cmd == "bars":
            import_bars(
                conn,
                Path(args.zip).resolve(),
                args.kind, args.adj, args.start,
                limit=args.limit, skip_existing=args.skip_existing,
            )
        elif args.cmd == "delisted":
            import_delisted(conn, Path(args.data_dir).resolve())
        # 收尾
        conn.execute("ANALYZE")
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    main()
