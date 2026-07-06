"""预置股票池清单。

只保留市值靠前的标的，按"宽基 / 行业 ETF / 大市值个股"组织。
"""
from typing import Dict, List, TypedDict


class StockItem(TypedDict):
    ts_code: str
    name: str
    market: str       # A / HK
    industry: str


class Pool(TypedDict):
    code: str
    name: str
    market: str       # A / HK / MIX
    category: str     # etf / stock / broad
    items: List[StockItem]


# ---------------- A 股宽基 ETF ----------------
BROAD_ETF: List[StockItem] = [
    {"ts_code": "510300.SH", "name": "沪深300ETF", "market": "A", "industry": "宽基"},
    {"ts_code": "510500.SH", "name": "中证500ETF", "market": "A", "industry": "宽基"},
    {"ts_code": "510050.SH", "name": "上证50ETF", "market": "A", "industry": "宽基"},
    {"ts_code": "159915.SZ", "name": "创业板ETF", "market": "A", "industry": "宽基"},
    {"ts_code": "588000.SH", "name": "科创50ETF", "market": "A", "industry": "宽基"},
    {"ts_code": "159949.SZ", "name": "创业板50ETF", "market": "A", "industry": "宽基"},
]


# ---------------- A 股行业 ETF ----------------
A_TECH_ETF: List[StockItem] = [
    {"ts_code": "515050.SH", "name": "5G通信ETF", "market": "A", "industry": "科技"},
    {"ts_code": "512760.SH", "name": "芯片ETF", "market": "A", "industry": "半导体"},
    {"ts_code": "159995.SZ", "name": "芯片ETF(深)", "market": "A", "industry": "半导体"},
    {"ts_code": "588080.SH", "name": "科创板50ETF", "market": "A", "industry": "科技"},
    {"ts_code": "159819.SZ", "name": "人工智能AIETF", "market": "A", "industry": "AI"},
    {"ts_code": "515000.SH", "name": "科技龙头ETF", "market": "A", "industry": "科技"},
    {"ts_code": "512720.SH", "name": "计算机ETF", "market": "A", "industry": "计算机"},
    {"ts_code": "159939.SZ", "name": "信息技术ETF", "market": "A", "industry": "科技"},
]

A_NEWENERGY_ETF: List[StockItem] = [
    {"ts_code": "159611.SZ", "name": "电力ETF", "market": "A", "industry": "电力"},
    {"ts_code": "561700.SH", "name": "电力公用事业ETF", "market": "A", "industry": "电力"},
    {"ts_code": "515030.SH", "name": "新能源汽车ETF", "market": "A", "industry": "新能源"},
    {"ts_code": "515790.SH", "name": "光伏ETF", "market": "A", "industry": "光伏"},
    {"ts_code": "159755.SZ", "name": "电池ETF", "market": "A", "industry": "电池"},
    {"ts_code": "516160.SH", "name": "新能源ETF", "market": "A", "industry": "新能源"},
]

A_CONSUMER_ETF: List[StockItem] = [
    {"ts_code": "159928.SZ", "name": "消费ETF", "market": "A", "industry": "消费"},
    {"ts_code": "510150.SH", "name": "消费ETF(50)", "market": "A", "industry": "消费"},
    {"ts_code": "512690.SH", "name": "酒ETF", "market": "A", "industry": "白酒"},
    {"ts_code": "159996.SZ", "name": "家电ETF", "market": "A", "industry": "家电"},
    {"ts_code": "515170.SH", "name": "食品饮料ETF", "market": "A", "industry": "食品饮料"},
]

A_MEDICAL_ETF: List[StockItem] = [
    {"ts_code": "512010.SH", "name": "医药ETF", "market": "A", "industry": "医药"},
    {"ts_code": "512170.SH", "name": "医疗ETF", "market": "A", "industry": "医疗"},
    {"ts_code": "159929.SZ", "name": "医药卫生ETF", "market": "A", "industry": "医药"},
    {"ts_code": "159992.SZ", "name": "创新药ETF", "market": "A", "industry": "创新药"},
]

A_FINANCE_ETF: List[StockItem] = [
    {"ts_code": "512880.SH", "name": "证券ETF", "market": "A", "industry": "证券"},
    {"ts_code": "512800.SH", "name": "银行ETF", "market": "A", "industry": "银行"},
    {"ts_code": "512000.SH", "name": "券商ETF", "market": "A", "industry": "证券"},
    {"ts_code": "510230.SH", "name": "金融ETF", "market": "A", "industry": "金融"},
]

A_DEFENSE_ETF: List[StockItem] = [
    {"ts_code": "512660.SH", "name": "军工ETF", "market": "A", "industry": "军工"},
    {"ts_code": "512710.SH", "name": "国防ETF", "market": "A", "industry": "军工"},
]

A_RESOURCE_ETF: List[StockItem] = [
    {"ts_code": "512400.SH", "name": "有色金属ETF", "market": "A", "industry": "有色"},
    {"ts_code": "515220.SH", "name": "煤炭ETF", "market": "A", "industry": "煤炭"},
    {"ts_code": "159611.SZ", "name": "电力ETF", "market": "A", "industry": "电力"},
]

A_MEDIA_ETF: List[StockItem] = [
    {"ts_code": "512980.SH", "name": "传媒ETF", "market": "A", "industry": "传媒"},
    {"ts_code": "159869.SZ", "name": "游戏ETF", "market": "A", "industry": "游戏"},
]


# ---------------- 港股 ETF（在 A 股上市，跟踪港股指数）----------------
HK_ETF: List[StockItem] = [
    {"ts_code": "513130.SH", "name": "恒生科技ETF", "market": "A", "industry": "港股科技"},
    {"ts_code": "513180.SH", "name": "恒生科技指数ETF", "market": "A", "industry": "港股科技"},
    {"ts_code": "159792.SZ", "name": "恒生科技ETF(深)", "market": "A", "industry": "港股科技"},
    {"ts_code": "513330.SH", "name": "恒生互联网ETF", "market": "A", "industry": "港股互联网"},
    {"ts_code": "513050.SH", "name": "中概互联网ETF", "market": "A", "industry": "中概互联"},
    {"ts_code": "513900.SH", "name": "恒生国企ETF", "market": "A", "industry": "港股宽基"},
    {"ts_code": "159920.SZ", "name": "恒生ETF", "market": "A", "industry": "港股宽基"},
    {"ts_code": "513060.SH", "name": "恒生医疗ETF", "market": "A", "industry": "港股医疗"},
    {"ts_code": "513630.SH", "name": "港股通高股息ETF", "market": "A", "industry": "港股红利"},
]


# ---------------- A 股大市值个股（沪深 Top50 代表）----------------
A_LARGE_CAP_STOCKS: List[StockItem] = [
    {"ts_code": "600519.SH", "name": "贵州茅台", "market": "A", "industry": "白酒"},
    {"ts_code": "601398.SH", "name": "工商银行", "market": "A", "industry": "银行"},
    {"ts_code": "601288.SH", "name": "农业银行", "market": "A", "industry": "银行"},
    {"ts_code": "601857.SH", "name": "中国石油", "market": "A", "industry": "石油"},
    {"ts_code": "600941.SH", "name": "中国移动", "market": "A", "industry": "通信"},
    {"ts_code": "601318.SH", "name": "中国平安", "market": "A", "industry": "保险"},
    {"ts_code": "600036.SH", "name": "招商银行", "market": "A", "industry": "银行"},
    {"ts_code": "601628.SH", "name": "中国人寿", "market": "A", "industry": "保险"},
    {"ts_code": "601988.SH", "name": "中国银行", "market": "A", "industry": "银行"},
    {"ts_code": "601088.SH", "name": "中国神华", "market": "A", "industry": "煤炭"},
    {"ts_code": "300750.SZ", "name": "宁德时代", "market": "A", "industry": "电池"},
    {"ts_code": "000858.SZ", "name": "五粮液", "market": "A", "industry": "白酒"},
    {"ts_code": "002594.SZ", "name": "比亚迪", "market": "A", "industry": "新能源车"},
    {"ts_code": "002415.SZ", "name": "海康威视", "market": "A", "industry": "安防"},
    {"ts_code": "000333.SZ", "name": "美的集团", "market": "A", "industry": "家电"},
    {"ts_code": "002475.SZ", "name": "立讯精密", "market": "A", "industry": "电子"},
    {"ts_code": "601012.SH", "name": "隆基绿能", "market": "A", "industry": "光伏"},
    {"ts_code": "600900.SH", "name": "长江电力", "market": "A", "industry": "电力"},
    {"ts_code": "601899.SH", "name": "紫金矿业", "market": "A", "industry": "有色"},
    {"ts_code": "601888.SH", "name": "中国中免", "market": "A", "industry": "免税"},
    {"ts_code": "600276.SH", "name": "恒瑞医药", "market": "A", "industry": "医药"},
    {"ts_code": "600887.SH", "name": "伊利股份", "market": "A", "industry": "乳业"},
    {"ts_code": "300059.SZ", "name": "东方财富", "market": "A", "industry": "证券"},
    {"ts_code": "000725.SZ", "name": "京东方A", "market": "A", "industry": "面板"},
    {"ts_code": "600031.SH", "name": "三一重工", "market": "A", "industry": "机械"},
    {"ts_code": "600104.SH", "name": "上汽集团", "market": "A", "industry": "汽车"},
    {"ts_code": "600690.SH", "name": "海尔智家", "market": "A", "industry": "家电"},
    {"ts_code": "600436.SH", "name": "片仔癀", "market": "A", "industry": "中药"},
    {"ts_code": "300015.SZ", "name": "爱尔眼科", "market": "A", "industry": "医疗服务"},
    {"ts_code": "300760.SZ", "name": "迈瑞医疗", "market": "A", "industry": "医疗器械"},
    {"ts_code": "002304.SZ", "name": "洋河股份", "market": "A", "industry": "白酒"},
    {"ts_code": "601166.SH", "name": "兴业银行", "market": "A", "industry": "银行"},
    {"ts_code": "600048.SH", "name": "保利发展", "market": "A", "industry": "地产"},
    {"ts_code": "600030.SH", "name": "中信证券", "market": "A", "industry": "证券"},
    {"ts_code": "601225.SH", "name": "陕西煤业", "market": "A", "industry": "煤炭"},
    {"ts_code": "601728.SH", "name": "中国电信", "market": "A", "industry": "通信"},
    {"ts_code": "600009.SH", "name": "上海机场", "market": "A", "industry": "机场"},
    {"ts_code": "601668.SH", "name": "中国建筑", "market": "A", "industry": "建筑"},
    {"ts_code": "601138.SH", "name": "工业富联", "market": "A", "industry": "电子"},
    {"ts_code": "002230.SZ", "name": "科大讯飞", "market": "A", "industry": "AI"},
    {"ts_code": "600406.SH", "name": "国电南瑞", "market": "A", "industry": "电力设备"},
    {"ts_code": "002714.SZ", "name": "牧原股份", "market": "A", "industry": "养殖"},
    {"ts_code": "300124.SZ", "name": "汇川技术", "market": "A", "industry": "工控"},
    {"ts_code": "002241.SZ", "name": "歌尔股份", "market": "A", "industry": "电子"},
    {"ts_code": "600196.SH", "name": "复星医药", "market": "A", "industry": "医药"},
    {"ts_code": "600585.SH", "name": "海螺水泥", "market": "A", "industry": "建材"},
    {"ts_code": "601336.SH", "name": "新华保险", "market": "A", "industry": "保险"},
    {"ts_code": "601066.SH", "name": "中信建投", "market": "A", "industry": "证券"},
    {"ts_code": "600028.SH", "name": "中国石化", "market": "A", "industry": "石油"},
    {"ts_code": "601985.SH", "name": "中国核电", "market": "A", "industry": "电力"},
]


# ---------------- 港股大市值个股（恒指 / 恒科 代表）----------------
HK_LARGE_CAP_STOCKS: List[StockItem] = [
    {"ts_code": "00700.HK", "name": "腾讯控股", "market": "HK", "industry": "互联网"},
    {"ts_code": "09988.HK", "name": "阿里巴巴-W", "market": "HK", "industry": "互联网"},
    {"ts_code": "03690.HK", "name": "美团-W", "market": "HK", "industry": "互联网"},
    {"ts_code": "01810.HK", "name": "小米集团-W", "market": "HK", "industry": "硬件"},
    {"ts_code": "09618.HK", "name": "京东集团-SW", "market": "HK", "industry": "电商"},
    {"ts_code": "09999.HK", "name": "网易-S", "market": "HK", "industry": "游戏"},
    {"ts_code": "01024.HK", "name": "快手-W", "market": "HK", "industry": "互联网"},
    {"ts_code": "09888.HK", "name": "百度集团-SW", "market": "HK", "industry": "AI"},
    {"ts_code": "00981.HK", "name": "中芯国际", "market": "HK", "industry": "半导体"},
    {"ts_code": "02382.HK", "name": "舜宇光学科技", "market": "HK", "industry": "电子"},
    {"ts_code": "00005.HK", "name": "汇丰控股", "market": "HK", "industry": "银行"},
    {"ts_code": "01299.HK", "name": "友邦保险", "market": "HK", "industry": "保险"},
    {"ts_code": "00388.HK", "name": "香港交易所", "market": "HK", "industry": "金融"},
    {"ts_code": "01398.HK", "name": "工商银行", "market": "HK", "industry": "银行"},
    {"ts_code": "00939.HK", "name": "建设银行", "market": "HK", "industry": "银行"},
    {"ts_code": "00941.HK", "name": "中国移动", "market": "HK", "industry": "通信"},
    {"ts_code": "00883.HK", "name": "中国海洋石油", "market": "HK", "industry": "石油"},
    {"ts_code": "00857.HK", "name": "中国石油股份", "market": "HK", "industry": "石油"},
    {"ts_code": "00001.HK", "name": "长和", "market": "HK", "industry": "综合"},
    {"ts_code": "00016.HK", "name": "新鸿基地产", "market": "HK", "industry": "地产"},
]


# ---------------- 池注册表 ----------------
POOLS: Dict[str, Pool] = {
    "broad_etf":       {"code": "broad_etf",       "name": "宽基 ETF",         "market": "A",  "category": "etf",   "items": BROAD_ETF},
    "a_tech_etf":      {"code": "a_tech_etf",      "name": "A股科技/AI/半导体ETF", "market": "A",  "category": "etf",   "items": A_TECH_ETF},
    "a_newenergy_etf": {"code": "a_newenergy_etf", "name": "A股新能源/电力ETF",   "market": "A",  "category": "etf",   "items": A_NEWENERGY_ETF},
    "a_consumer_etf":  {"code": "a_consumer_etf",  "name": "A股消费ETF",        "market": "A",  "category": "etf",   "items": A_CONSUMER_ETF},
    "a_medical_etf":   {"code": "a_medical_etf",   "name": "A股医药ETF",        "market": "A",  "category": "etf",   "items": A_MEDICAL_ETF},
    "a_finance_etf":   {"code": "a_finance_etf",   "name": "A股金融/券商/银行ETF", "market": "A",  "category": "etf",   "items": A_FINANCE_ETF},
    "a_defense_etf":   {"code": "a_defense_etf",   "name": "A股军工ETF",         "market": "A",  "category": "etf",   "items": A_DEFENSE_ETF},
    "a_resource_etf":  {"code": "a_resource_etf",  "name": "A股资源/有色/煤炭ETF", "market": "A",  "category": "etf",   "items": A_RESOURCE_ETF},
    "a_media_etf":     {"code": "a_media_etf",     "name": "A股传媒/游戏ETF",     "market": "A",  "category": "etf",   "items": A_MEDIA_ETF},
    "hk_etf":          {"code": "hk_etf",          "name": "港股ETF（A股上市）",   "market": "MIX","category": "etf",   "items": HK_ETF},
    "a_large_cap":     {"code": "a_large_cap",     "name": "A股大市值个股",      "market": "A",  "category": "stock", "items": A_LARGE_CAP_STOCKS},
    "hk_large_cap":    {"code": "hk_large_cap",    "name": "港股大市值个股",      "market": "HK", "category": "stock", "items": HK_LARGE_CAP_STOCKS},
}


def all_items_unique() -> List[StockItem]:
    """返回所有标的（去重，按 ts_code）。"""
    seen = {}
    for pool in POOLS.values():
        for item in pool["items"]:
            if item["ts_code"] not in seen:
                seen[item["ts_code"]] = item
    return list(seen.values())


def get_pool(code: str) -> Pool:
    if code not in POOLS:
        raise KeyError(f"Pool not found: {code}")
    return POOLS[code]


def find_item(ts_code: str) -> StockItem | None:
    for item in all_items_unique():
        if item["ts_code"] == ts_code:
            return item
    return None
