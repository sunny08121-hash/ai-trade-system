"""刷新全市场实时快照（PE/PB/市值/换手率）→ stock_snapshots 表。

策略：每天收盘后跑一次（或用户手动 / 启动时跑），选股引擎只读本地。
"""
from __future__ import annotations

import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    from app.data.realtime_quote import fetch_quotes
    from app.database import init_db

    db_path = Path(__file__).resolve().parents[1] / "trade_assistant.db"
    init_db()

    conn = sqlite3.connect(str(db_path))
    conn.executescript("PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;")
    cur = conn.cursor()

    cur.execute("SELECT ts_code FROM stocks WHERE market='A' AND (is_delisted=0 OR is_delisted IS NULL)")
    ts_codes = [r[0] for r in cur.fetchall()]
    print(f"📥 拉取 {len(ts_codes)} 只 A 股快照（腾讯 qt.gtimg）...")

    t0 = time.time()
    df = fetch_quotes(ts_codes, chunk_size=80, timeout=20)
    print(f"  网络耗时 {time.time()-t0:.1f}s，得到 {len(df)} 行")

    today = datetime.now().date().isoformat()
    rows = []
    for _, r in df.iterrows():
        rows.append((
            r["ts_code"], r.get("name"),
            r.get("close"), r.get("pre_close"), r.get("open"), r.get("high"), r.get("low"),
            r.get("pct_chg"), r.get("turnover_rate"),
            r.get("pe"), r.get("pb"),
            r.get("total_mv"), r.get("circ_mv"),
            today,
            datetime.utcnow().isoformat(),
        ))

    cur.executemany(
        """
        INSERT INTO stock_snapshots
          (ts_code, name, close, pre_close, open, high, low, pct_chg, turnover_rate,
           pe, pb, total_mv, circ_mv, snapshot_date, updated_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(ts_code) DO UPDATE SET
          name=excluded.name, close=excluded.close, pre_close=excluded.pre_close,
          open=excluded.open, high=excluded.high, low=excluded.low,
          pct_chg=excluded.pct_chg, turnover_rate=excluded.turnover_rate,
          pe=excluded.pe, pb=excluded.pb,
          total_mv=excluded.total_mv, circ_mv=excluded.circ_mv,
          snapshot_date=excluded.snapshot_date, updated_at=excluded.updated_at
        """,
        rows,
    )
    conn.commit()
    cur.execute("ANALYZE")
    print(f"✅ 已写入 {len(rows)} 行快照，总耗时 {time.time()-t0:.1f}s")
    conn.close()


if __name__ == "__main__":
    main()
