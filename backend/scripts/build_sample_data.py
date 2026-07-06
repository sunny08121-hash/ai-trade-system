"""构建体积约 10 MB 的开箱测试数据集（20 只标的，2020 起）。

产物（写入 `data/sample/`）：
  - sample_stocks.csv       —— 20 只标的的元信息（含 TS代码/名称/行业/上市日期）
  - sample_calendar.csv     —— 2020-01-01 起的交易日历
  - sample_daily_qfq.csv    —— 20 只标的的日线（前复权）；单文件汇总，导入极快

同一格式与生产数据完全一致（12 列中文表头 + 交易日历 + 股票列表），可以被
`import_offline.py` 直接复用；也可以被 `startup_seed.py` 在应用启动时零依赖地加载。
"""
from __future__ import annotations

import csv
import io
import sys
import zipfile
from pathlib import Path

# 覆盖多行业 40 只：银行 / 保险 / 白酒 / 消费 / 新能源 / 半导体 / 医药 / 军工 /
# 地产 / 建材 / 电商 / 家电 / 通信 / 有色 / 化工 / 汽车 / 券商 / 机械
SAMPLE_TICKERS: list[tuple[str, str]] = [
    # 金融
    ("000001", "平安银行"),
    ("600036", "招商银行"),
    ("601318", "中国平安"),
    ("601398", "工商银行"),
    ("600030", "中信证券"),
    # 白酒 & 消费
    ("600519", "贵州茅台"),
    ("000858", "五粮液"),
    ("000568", "泸州老窖"),
    ("600887", "伊利股份"),
    ("603288", "海天味业"),
    ("601888", "中国中免"),
    # 家电
    ("000651", "格力电器"),
    ("000333", "美的集团"),
    ("600690", "海尔智家"),
    # 新能源 & 汽车
    ("300750", "宁德时代"),
    ("002594", "比亚迪"),
    ("601012", "隆基绿能"),
    ("601633", "长城汽车"),
    ("600104", "上汽集团"),
    # 医药
    ("600276", "恒瑞医药"),
    ("300760", "迈瑞医疗"),
    ("300015", "爱尔眼科"),
    ("603259", "药明康德"),
    # 半导体 / 科技
    ("002415", "海康威视"),
    ("000725", "京东方A"),
    ("000063", "中兴通讯"),
    ("300059", "东方财富"),
    ("002230", "科大讯飞"),
    ("688981", "中芯国际"),
    ("688111", "金山办公"),
    # 有色 & 化工 & 建材
    ("601899", "紫金矿业"),
    ("600585", "海螺水泥"),
    ("600028", "中国石化"),
    ("601857", "中国石油"),
    # 军工 & 机械
    ("600760", "中航沈飞"),
    ("601766", "中国中车"),
    # 地产 & 港口 & 电力
    ("000002", "万科A"),
    ("601668", "中国建筑"),
    ("600900", "长江电力"),
    ("601088", "中国神华"),
]

START_DATE = "2020-01-01"


def to_ts_code(code: str) -> str:
    if code.startswith(("6", "9")):
        return f"{code}.SH"
    if code.startswith(("4", "8")):
        return f"{code}.BJ"
    return f"{code}.SZ"


def extract_daily(zip_path: Path, out_csv: Path) -> int:
    """从 daily_qfq.zip 抽出样本标的，合并成一个 CSV。

    输出列（在原 12 列基础上前置 ts_code，方便直接 pandas.read_csv 后按代码分组）：
      ts_code, 日期, 开盘, 收盘, 最高, 最低, 涨跌额, 涨跌幅, 振幅, 换手率, 成交量, 成交额
    """
    codes = {c for c, _ in SAMPLE_TICKERS}
    n_rows = 0
    with zipfile.ZipFile(zip_path, "r") as zf, out_csv.open("w", encoding="utf-8", newline="") as fo:
        writer = csv.writer(fo)
        writer.writerow([
            "ts_code", "日期", "开盘", "收盘", "最高", "最低",
            "涨跌额", "涨跌幅", "振幅", "换手率", "成交量", "成交额",
        ])
        # 只处理需要的文件
        for name in zf.namelist():
            base = name.split("/")[-1]
            if not base.endswith(".csv"):
                continue
            code = base.split("_")[0]
            if code not in codes:
                continue
            ts_code = to_ts_code(code)
            with zf.open(name) as fh:
                text = fh.read().decode("utf-8", errors="ignore")
            reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
            for row in reader:
                d = (row.get("日期") or "").strip().replace("/", "-")
                if not d or d < START_DATE:
                    continue
                writer.writerow([
                    ts_code, d,
                    row.get("开盘", ""), row.get("收盘", ""),
                    row.get("最高", ""), row.get("最低", ""),
                    row.get("涨跌额", ""), row.get("涨跌幅", ""),
                    row.get("振幅", ""), row.get("换手率", ""),
                    row.get("成交量", ""), row.get("成交额", ""),
                ])
                n_rows += 1
    return n_rows


def slim_stock_list(src: Path, out: Path) -> int:
    """从股票列表.csv 挑出样本标的写入。"""
    codes = {c for c, _ in SAMPLE_TICKERS}
    n = 0
    with src.open("r", encoding="utf-8-sig") as fi, out.open("w", encoding="utf-8", newline="") as fo:
        reader = csv.DictReader(fi)
        writer = csv.DictWriter(fo, fieldnames=reader.fieldnames)
        writer.writeheader()
        for row in reader:
            code = (row.get("股票代码") or "").strip()
            if code in codes:
                writer.writerow(row)
                n += 1
    return n


def slim_calendar(src: Path, out: Path) -> int:
    """交易日历：只保留 2020-01-01 起。"""
    n = 0
    with src.open("r", encoding="utf-8-sig") as fi, out.open("w", encoding="utf-8", newline="") as fo:
        reader = csv.DictReader(fi)
        writer = csv.DictWriter(fo, fieldnames=reader.fieldnames)
        writer.writeheader()
        for row in reader:
            d = (row.get("日期") or "").strip().replace("/", "-")
            if d and d >= START_DATE:
                writer.writerow(row)
                n += 1
    return n


def main():
    project_root = Path(__file__).resolve().parents[2]
    data_dir = project_root / "data"
    out_dir = data_dir / "sample"
    out_dir.mkdir(parents=True, exist_ok=True)

    zip_path = data_dir / "daily_qfq.zip"
    stocks_csv = data_dir / "股票列表.csv"
    cal_csv = data_dir / "交易日历.csv"

    for f in [zip_path, stocks_csv, cal_csv]:
        if not f.exists():
            print(f"❌ 缺失源文件：{f}", file=sys.stderr)
            sys.exit(1)

    n_bars = extract_daily(zip_path, out_dir / "sample_daily_qfq.csv")
    n_stocks = slim_stock_list(stocks_csv, out_dir / "sample_stocks.csv")
    n_cal = slim_calendar(cal_csv, out_dir / "sample_calendar.csv")

    print(f"✅ sample_daily_qfq.csv : {n_bars:,} rows across {len(SAMPLE_TICKERS)} tickers")
    print(f"✅ sample_stocks.csv    : {n_stocks} rows")
    print(f"✅ sample_calendar.csv  : {n_cal} rows")
    for f in out_dir.iterdir():
        print(f"   {f.name}: {f.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
