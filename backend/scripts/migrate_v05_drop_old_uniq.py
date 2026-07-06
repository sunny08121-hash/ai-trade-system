"""V0.5 迁移补丁：去掉 daily_bars 表旧的 (ts_code, trade_date) UNIQUE 约束。

通过 "新建表 → 复制 → 重命名" 的标准方式（SQLite 不支持 DROP CONSTRAINT）。
"""
from __future__ import annotations

import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    db_path = Path(__file__).resolve().parents[1] / "trade_assistant.db"
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        "PRAGMA journal_mode=WAL; PRAGMA synchronous=OFF; PRAGMA cache_size=-300000;"
    )
    cur = conn.cursor()

    # 探测：是否还有旧 UNIQUE
    cur.execute("SELECT sql FROM sqlite_master WHERE name='daily_bars' AND type='table'")
    sql = cur.fetchone()[0]
    if "uix_ts_date" not in sql and "UNIQUE (ts_code, trade_date)" not in sql:
        print("✅ 表已无旧 UNIQUE 约束")
        return

    print("🔧 开始重建 daily_bars 表，去掉旧 UNIQUE(ts_code,trade_date)...")
    t0 = time.time()
    cur.execute("BEGIN")
    cur.executescript(
        """
        CREATE TABLE daily_bars_new (
            id INTEGER NOT NULL PRIMARY KEY,
            ts_code VARCHAR(20) NOT NULL,
            trade_date DATE NOT NULL,
            adj_type VARCHAR(8) NOT NULL DEFAULT 'none',
            open FLOAT, high FLOAT, low FLOAT, close FLOAT,
            pre_close FLOAT, change FLOAT, pct_chg FLOAT,
            amplitude FLOAT, turnover_rate FLOAT,
            vol FLOAT, amount FLOAT,
            CONSTRAINT uix_ts_date_adj UNIQUE (ts_code, trade_date, adj_type)
        );

        INSERT INTO daily_bars_new
        (id, ts_code, trade_date, adj_type, open, high, low, close,
         pre_close, change, pct_chg, amplitude, turnover_rate, vol, amount)
        SELECT
          id, ts_code, trade_date, COALESCE(adj_type,'none'), open, high, low, close,
          pre_close, change, pct_chg, amplitude, turnover_rate, vol, amount
        FROM daily_bars;
        """
    )
    cur.execute("DROP TABLE daily_bars")
    cur.execute("ALTER TABLE daily_bars_new RENAME TO daily_bars")
    cur.executescript(
        """
        CREATE INDEX ix_ts_date ON daily_bars(ts_code, trade_date);
        CREATE INDEX ix_daily_bars_trade_date ON daily_bars(trade_date);
        CREATE INDEX ix_daily_bars_ts_code ON daily_bars(ts_code);
        CREATE INDEX ix_daily_bars_adj_type ON daily_bars(adj_type);
        CREATE INDEX ix_ts_adj_date ON daily_bars(ts_code, adj_type, trade_date);
        """
    )
    conn.commit()
    print(f"✅ 重建完成，耗时 {time.time()-t0:.1f}s")

    cur.execute("ANALYZE")
    conn.commit()
    cur.execute("SELECT COUNT(*) FROM daily_bars")
    print(f"📊 daily_bars 总行数：{cur.fetchone()[0]}")
    conn.close()


if __name__ == "__main__":
    main()
