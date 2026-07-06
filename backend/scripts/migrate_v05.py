"""V0.5 数据库迁移：补齐离线数据全字段。

幂等：可重复执行，已存在的列/表会跳过。
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


# === 增量列：表名 -> [(列名, 类型, 默认)] ===
ADD_COLUMNS = {
    "stocks": [
        ("symbol", "VARCHAR(16)", None),
        ("fullname", "VARCHAR(256)", None),
        ("enname", "VARCHAR(256)", None),
        ("pinyin", "VARCHAR(32)", None),
        ("area", "VARCHAR(64)", None),
        ("market_type", "VARCHAR(32)", None),
        ("exchange", "VARCHAR(16)", None),
        ("list_date", "DATE", None),
        ("delist_date", "DATE", None),
        ("is_delisted", "BOOLEAN", "0"),
        ("actual_controller", "VARCHAR(128)", None),
        ("controller_type", "VARCHAR(64)", None),
        ("list_status", "VARCHAR(8)", "'L'"),
    ],
    "daily_bars": [
        ("amplitude", "FLOAT", None),
        ("turnover_rate", "FLOAT", None),
        ("adj_type", "VARCHAR(8)", "'none'"),
    ],
}

# === 新增索引 ===
ADD_INDEXES = [
    ("ix_stocks_symbol", "stocks", "(symbol)"),
    ("ix_stocks_industry", "stocks", "(industry)"),
    ("ix_stocks_market_type", "stocks", "(market_type)"),
    ("ix_stocks_exchange", "stocks", "(exchange)"),
    ("ix_stocks_list_date", "stocks", "(list_date)"),
    ("ix_stocks_delist_date", "stocks", "(delist_date)"),
    ("ix_stocks_is_delisted", "stocks", "(is_delisted)"),
    ("ix_stocks_area", "stocks", "(area)"),
    ("ix_daily_bars_adj_type", "daily_bars", "(adj_type)"),
    ("ix_ts_adj_date", "daily_bars", "(ts_code, adj_type, trade_date)"),
]


def existing_columns(cur, table: str) -> set[str]:
    cur.execute(f"PRAGMA table_info({table})")
    return {row[1] for row in cur.fetchall()}


def table_exists(cur, table: str) -> bool:
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,))
    return cur.fetchone() is not None


def index_exists(cur, idx: str) -> bool:
    cur.execute("SELECT name FROM sqlite_master WHERE type='index' AND name=?", (idx,))
    return cur.fetchone() is not None


def add_column_if_missing(cur, table: str, col: str, ddl: str, default):
    if col in existing_columns(cur, table):
        return False
    sql = f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"
    if default is not None:
        sql += f" DEFAULT {default}"
    cur.execute(sql)
    print(f"  + {table}.{col}")
    return True


def main():
    db_path = Path(__file__).resolve().parents[1] / "trade_assistant.db"
    if not db_path.exists():
        sys.exit(f"❌ 找不到数据库 {db_path}")

    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA cache_size=-200000;"
    )
    cur = conn.cursor()

    print(f"📍 迁移数据库：{db_path}")

    # 1. 旧表加字段
    for table, cols in ADD_COLUMNS.items():
        if not table_exists(cur, table):
            print(f"⚠️  表 {table} 不存在，将由 ORM init_db() 创建")
            continue
        print(f"📐 ALTER TABLE {table} ADD COLUMNS ...")
        for col, ddl, default in cols:
            add_column_if_missing(cur, table, col, ddl, default)

    # 2. 把已有 daily_bars 的 adj_type 全部置为 'none'（旧导入默认）
    cur.execute("UPDATE daily_bars SET adj_type='none' WHERE adj_type IS NULL")
    print(f"  ↻ daily_bars.adj_type 已回填 'none'，影响 {cur.rowcount} 行")

    # 3. 重建唯一约束（旧约束基于 (ts_code, trade_date)，新约束加上 adj_type）
    #    SQLite 不支持直接修改 UNIQUE 约束。检测旧索引名 uix_ts_date，若存在则改为允许多复权类型并存。
    cur.execute("SELECT name FROM sqlite_master WHERE type='index' AND name='sqlite_autoindex_daily_bars_1'")
    # 旧 UNIQUE 由于挂在表上无法 drop，保持兼容：导入时强制 adj_type 唯一时多 ts/adj 组合需注意
    # 折中方案：通过创建新唯一索引绕过，让逻辑层把 (ts_code,trade_date,adj_type) 视为主键
    if not index_exists(cur, "uix_ts_date_adj"):
        try:
            cur.execute("CREATE UNIQUE INDEX uix_ts_date_adj ON daily_bars(ts_code, trade_date, adj_type)")
            print("  + UNIQUE INDEX uix_ts_date_adj")
        except sqlite3.IntegrityError as e:
            print(f"  ⚠️  无法创建 uix_ts_date_adj（{e}），需先清理重复行；保留旧 (ts_code,trade_date) 唯一约束")

    # 4. 新增索引
    for idx, table, cols in ADD_INDEXES:
        if not table_exists(cur, table):
            continue
        if index_exists(cur, idx):
            continue
        try:
            cur.execute(f"CREATE INDEX {idx} ON {table}{cols}")
            print(f"  + INDEX {idx}")
        except sqlite3.OperationalError as e:
            print(f"  ⚠️  跳过索引 {idx}：{e}")

    conn.commit()

    # 5. 创建未被 ORM 自动管理的新表（ORM init_db 会处理，这里兜底）
    from app.database import init_db
    init_db()

    cur.execute("ANALYZE")
    conn.commit()
    conn.close()
    print("✅ 迁移完成")


if __name__ == "__main__":
    main()
