# 🚀 AI-Trade-Assistant

**🌐 言語 / Language / 语言 / 언어**：[简体中文](README.md) · [English](README.en.md) · **日本語** · [한국어](README.ko.md)

> **AI に銘柄選定・戦略作成・バックテストを任せよう —— 「PER 20 未満で下落が続く優良株を探して」から、資産曲線とリスク指標付きの完全なバックテストレポートまで、1 分以内で完結。**

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Vue](https://img.shields.io/badge/Vue-3.4-4FC08D?logo=vue.js&logoColor=white)](https://vuejs.org)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Data](https://img.shields.io/badge/Data-5800%2B%20Stocks-orange)]()
[![LLM](https://img.shields.io/badge/LLM-Qwen3%20%2F%20DeepSeek-9333EA)]()

**個人投資家・クオンツ愛好家向けの AI 定量分析アシスタント**。自然言語で取引アイデアを入力するだけで、AI が **銘柄スクリーニング → 戦略解析 → 過去データによるバックテスト → レポート生成** の全工程を自動化します。ダークなテック風 UI と本格的なローソク足チャートを搭載し、5,800+ 銘柄の A 株オフラインデータセットを同梱。SQL のウィンドウ関数で全市場を秒単位でスキャンでき、外部データアカウントは不要です。

---

## ✨ 選ぶ理由

| 従来の定量分析ツール | AI-Trade-Assistant |
|---|---|
| Python で戦略コードを手書き | 🗣️ **自然言語 1 行** で戦略を設定 |
| データソースと API トークンを自前で用意 | 📦 **すぐ使える** 5,800+ 銘柄オフライン |
| スクリーニングは SQL を書く | 🧠 **LLM が意図を解釈** してフィルタに変換 |
| バックテスト結果は数字の羅列 | 📊 **ダークテック UI** + K 線 + 資産曲線 + Markdown レポート |
| 一度に 1 戦略のみ | 🧬 **パイプライン**：複数口座 × 複数戦略の並列バックテスト + 比較 |
| 単一 SQLite では非力 | ⚡ オプションで **Doris カラム型ストア**、億行を秒で返却 |

### 主な機能

- 🎯 **スマートスクリーナー** — 「PER<20、時価総額>1000 億、直近 3 日連続下落」→ 5,800 銘柄を約 34 秒でスキャン
- 🗣️ **自然言語戦略** — デュアル MA、RSI、MACD、ボリンジャー、グリッド、ドルコスト平均、タートル、N 日ブレイクアウトなど 13+ テンプレート
- 🖱️ **ビジュアル戦略ビルダー** — スライダーでパラメータ調整、リアルタイム JSON プレビュー + グリッド図、コード不要
- 💰 **仮想口座 & パイプラインバックテスト** — アグレッシブ / バランス / 保守的な口座を並列実行、複数戦略同時
- 📈 **プロ仕様のローソク足** — ローソク + MA(5/10/20/60) + 出来高サブチャート + 十字カーソル + ズーム、純 ECharts
- 🧾 **ワンクリック Markdown レポート** — 総リターン、年率、最大 DD、シャープ、勝率、取引履歴、年度別分析
- 🔌 **マルチデータソース切替** — 騰訊 / 新浪 / 東方財富 / Yahoo / AKShare / Tushare の 6 ソース fallback
- 🧪 **機械学習ラボ** — LightGBM / XGBoost / RandomForest による上下予測（オプション）

---

## 🖼️ UI プレビュー

> ダークテック美学 · 上昇緑・下落赤 · グラスモーフィズム · ネオンアクセント。

| ページ | 機能 |
|---|---|
| **ダッシュボード** | 12 種の銘柄プールの概要 + 4 ステップのオンボーディング |
| **データセンター** | 左：銘柄リスト、右：プロ仕様のローソク足 |
| **スクリーナー** | 自然言語入力 → LLM 解析 → 全市場 SQL スキャン → ヒット一覧 |
| **戦略設定** | 3 タブ：ビジュアルビルダー / 自然言語 / テンプレートライブラリ |
| **クイックバックテスト** | 銘柄 × 期間 × 資金 × 戦略 → 資産曲線 + 6 KPI + レポート |
| **仮想口座** | アグレッシブ / バランス / 保守的の 3 プリセット、色分け表示 |
| **パイプライン** | 口座 + 選銘戦略 + 売買戦略 → 一括実行 |
| **比較** | 資産曲線を正規化して重ね表示 + KPI 比較表 |

---

## 🚀 クイックスタート（3 分で起動）

### 前提
- Python 3.10+
- Node.js 18+
- （任意）LLM API キー — スマートスクリーナー & 戦略解析用。推奨：[SiliconFlow](https://cloud.siliconflow.cn/)（Qwen3 / DeepSeek、非常に安価）

### 1️⃣ クローン

```bash
git clone https://github.com/<your-name>/AI-Trade-Assistant.git
cd AI-Trade-Assistant
```

### 2️⃣ データ準備

#### 🎁 すぐ使える：内蔵サンプルデータ（申請不要）

リポジトリに **約 6 MB のサンプルデータ**（`data/sample/`）が同梱されています。**40 銘柄の A 株**（銀行 / 酒類 / 新エネルギー / 半導体 / 医薬 / 軍事など 10+ 業種）の 2020 年以降の日足（前方修正）、計 **6 万行以上の K 線** を含みます。

バックエンド初回起動時に**自動検出**：データベースが空の場合、`init_db()` の後に自動的にサンプルをインポートします（約 2 秒）。ログに `🌱 检测到空数据库，开始加载内置样本数据` と出力されます。インポート後すぐにスクリーニング / バックテスト / K 線チャートを体験できます。

> 💡 サンプルは `data/sample/` にあります（`.gitignore` ホワイトリスト）。`git clone` 後に既に存在し、追加操作は不要です。

#### 📦 完全データ（任意、5800+ 銘柄の全 A 株）

`data/` は 5,800+ 銘柄 A 株のオフライン K 線データ格納先です（zip 9 種：日足 / 週足 / 月足 × 無調整 / 前方修正 / 後方修正 + 個別銘柄 CSV + 上場廃止銘柄、**合計約 1.9 GB**）。

> 📦 **データはリポジトリに含まれません**：合計 ≈ 1.9 GB、単一ファイル最大 483 MB で GitHub の 100 MB 制限を大きく超えるため、`data/*.zip` と `data/*.csv` は gitignore 済みです。
>
> 📮 **データパックが必要な方**：**854505315@qq.com** までメールし、GitHub ID と用途（研究目的のみ、商用再配布不可）をお知らせください。
>
> 🔄 **メールを待ちたくない方**：バックエンド起動後、「データセンター」ページから必要な銘柄をオンラインで取得できます（騰訊 / 新浪 / 東方財富 fallback、数秒）。または Tushare トークンを設定すれば内蔵スクリプトで増分同期可能。

#### 📁 ディレクトリ規約

パックを受け取ったら、`data/` に展開してこの構造にします：

```
data/
├── 股票列表.csv          # メタ情報：ts_code / 名称 / 業種 / 上場日 …
├── 交易日历.csv          # A 株取引カレンダー（SSE / SZSE / BSE）
├── daily.zip             # 日足 · 無調整
├── daily_qfq.zip         # 日足 · 前方修正   ⭐ バックテスト推奨
├── daily_hfq.zip         # 日足 · 後方修正   （ファクター研究）
├── weekly.zip / weekly_qfq.zip / weekly_hfq.zip
├── monthly.zip / monthly_qfq.zip / monthly_hfq.zip
├── 个股_daily.zip        # 銘柄ごとに 1 CSV でパック
└── 退市股票/             # 上場廃止銘柄アーカイブ（任意）
```

> 注：中国語ファイル名 —— `股票列表.csv` = *銘柄一覧*、`交易日历.csv` = *取引カレンダー*、`个股_daily.zip` = *個別銘柄日足*、`退市股票` = *上場廃止銘柄*。インポートスクリプトはこの正確な名前に依存するため、リネームせずにご利用ください。

#### 📊 データフォーマット

**各 K 線 zip 内**は複数の UTF-8 CSV で、命名は `600519_daily.csv` / `000001_daily_qfq.csv` のようになります。列は **12 列（中国語ヘッダ）**：

| 列 | 型 | 意味 |
|---|---|---|
| `日期`（date） | `YYYY-MM-DD` または `YYYYMMDD` | 取引日 |
| `开盘` / `收盘` / `最高` / `最低`（open/close/high/low） | float | OHLC 価格（調整タイプに対応） |
| `涨跌额`（change） / `涨跌幅`（pct_chg） | float | 前日比 |
| `振幅`（amplitude） / `换手率`（turnover） | float | % |
| `成交量`（volume） | float | 単元（A 株） |
| `成交额`（amount） | float | 元 |

インポート時は先頭 6 桁の数字から市場サフィックスを自動判定（`6/9→.SH`、`4/8→.BJ`、その他 `→.SZ`）し、`daily_bars / weekly_bars / monthly_bars` に格納。`adj_type ∈ {none, qfq, hfq}` 列で調整タイプを区別します。詳細スキーマ：[`backend/app/models.py`](backend/app/models.py)。

#### 🗄️ ローカル DB へのインポート

解凍不要、スクリプトが zip を直読みします。**推奨順：メタ → K 線 → 上場廃止**：

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# ① メタ情報（銘柄一覧 + 取引カレンダー）—— 数秒
python scripts/import_offline.py meta --data-dir ../data

# ② 日足前方修正（バックテスト最頻）—— 約 3 分、752 万行
python scripts/import_offline.py bars --kind daily   --adj qfq --zip ../data/daily_qfq.zip --start 20200101

# ③ 週足 / 月足（任意、中長期研究用）
python scripts/import_offline.py bars --kind weekly  --adj qfq --zip ../data/weekly_qfq.zip  --start 20200101
python scripts/import_offline.py bars --kind monthly --adj qfq --zip ../data/monthly_qfq.zip --start 20200101

# ④ 上場廃止アーカイブ（任意、生存者バイアス研究用）
python scripts/import_offline.py delisted --data-dir ../data
```

**引数**：
- `--kind` : `daily` / `weekly` / `monthly`
- `--adj`  : `none` / `qfq`（前方修正） / `hfq`（後方修正）
- `--start`: 開始日（`YYYYMMDD`）、これより前の行はスキップ
- `--limit N` : 先頭 N 銘柄のみ（動作確認用）
- `--skip-existing` : 増分。100 行以上インポート済みの銘柄はスキップ

完了すると `backend/trade_assistant.db`（約 1.5 GB SQLite）が生成されます。バックエンドを起動しましょう。

### 3️⃣ 環境変数

```bash
cd backend
cp .env.example .env
# エディタで記入：
#   TUSHARE_TOKEN=xxx    （オンライン取得用、オフラインのみなら空でも可）
#   LLM_API_KEY=sk-xxx   （スマートスクリーナー / 戦略解析を有効化）
```

### 4️⃣ バックエンド起動

```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

- API ルート: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`

### 5️⃣ フロントエンド起動

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173 が開きます
```

ブラウザで `http://localhost:5173` を開いて開始！🎉

---

## 🎬 使い方例

### 例 1：ワンライン・スマートスクリーナー

「スクリーナー」ページで入力：
```
PER 15 未満、時価総額 500 億超、直近 5 営業日連続下落の銘柄を探して
```
LLM が解析 → 5,800 銘柄を SQL ウィンドウ関数でスキャン → ヒット一覧（約 30 秒）。

### 例 2：自然言語戦略

「戦略設定」ページで入力：
```
5 日 MA が 20 日 MA を上抜けたら買い、下抜けたら売り
```
構造化ルールを自動生成 → そのままバックテストへ。

### 例 3：マルチ戦略パイプライン

「パイプライン」ページで設定：
- 口座：**アグレッシブ A**（100 万、90% ポジション）
- 銘柄ソース：**スクリーナー**（低 PER 優良株）
- 売買戦略：**デュアル MA 5/20** + **タートル 20/10** + **グリッド ±10%**

一括実行 → 3 本の資産曲線を並べて比較 → 現在の相場に最適な戦略を発見。

---

## 🏗️ アーキテクチャ概要

```
┌────────────────────────────────────────────────────────┐
│               Vue 3 + Vite + Element Plus              │
│   Dashboard · DataCenter · Screener · Strategy · ...   │
└────────────┬───────────────────────────────────────────┘
             │ HTTPS  (Vite Proxy → :8000)
┌────────────▼───────────────────────────────────────────┐
│              FastAPI  (11 routers, 60+ endpoints)      │
│                                                        │
│  ┌─────────┐  ┌──────────┐  ┌─────────┐  ┌─────────┐   │
│  │Screener │  │ Strategy │  │Backtest │  │Pipeline │   │
│  └────┬────┘  └────┬─────┘  └────┬────┘  └────┬────┘   │
│       │            │             │             │       │
│  ┌────▼────────────▼─────────────▼─────────────▼────┐  │
│  │         LLM Adapter (OpenAI-compatible)          │  │
│  │       Qwen3 / DeepSeek / GPT / Claude            │  │
│  └──────────────────┬───────────────────────────────┘  │
│                     │                                  │
│  ┌──────────────────▼───────────────────────────────┐  │
│  │         Data Source Router (fallback)            │  │
│  │  Tencent → Sina → EastMoney → Yahoo → AKShare    │  │
│  └──────────────────┬───────────────────────────────┘  │
│                     │                                  │
│  ┌──────────────────▼───────────────────────────────┐  │
│  │  Storage Abstraction  (SQLite | Doris )          │  │
│  └──────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────┘
```

📖 **詳細アーキテクチャ**：[`docs/ARCHITECTURE.ja.md`](docs/ARCHITECTURE.ja.md)

---

## 📂 ディレクトリ構成

```
AI-Trade-Assistant/
├── README.md / README.en.md / README.ja.md / README.ko.md
├── docs/
│   └── ARCHITECTURE.md (+ .en / .ja / .ko)   # アーキテクチャ、4 言語
├── backend/                     # Python + FastAPI
│   ├── app/
│   │   ├── main.py             # FastAPI エントリ
│   │   ├── api/                # 11 ルータ
│   │   ├── data/               # 6 データソースアダプタ + ルータ
│   │   ├── strategy/           # 解析 / 内蔵テンプレート / シグナル生成
│   │   ├── backtest/           # バックテスト + パイプラインエンジン
│   │   ├── screener/           # SQL & Python の 2 エンジン
│   │   ├── llm/                # LLM クライアント + プロンプト工学
│   │   ├── ml/                 # ML 特徴量 & モデル
│   │   ├── report/             # Markdown レポート生成
│   │   ├── startup_seed.py     # 起動時サンプル自動インポート
│   │   └── store/              # SQLite / Doris ストレージ抽象
│   ├── scripts/
│   │   ├── import_offline.py   # zip → SQLite インポート
│   │   ├── build_sample_data.py # 内蔵サンプルデータセット構築
│   │   ├── build_factors.py    # ファクター構築
│   │   └── refresh_snapshot.py # リアルタイム更新
│   ├── requirements.txt
│   └── .env.example
├── frontend/                    # Vue 3 + TS + Element Plus
│   ├── src/
│   │   ├── views/              # 12 ページ
│   │   ├── components/         # KLineChart / StrategyBuilder
│   │   ├── api/index.ts        # axios + 型定義
│   │   ├── router/index.ts
│   │   └── utils/              # ECharts テーマ / 戦略解説
│   ├── package.json
│   └── vite.config.ts
├── data/                        # オフラインデータ（zip はコミットせず、メール申請）
│   ├── README.md               # データフォーマット & インポート
│   └── sample/                 # 🎁 内蔵サンプル（~6 MB、40 銘柄、コミット済み）
└── scripts/
    └── doris.sh                # Doris 起動スクリプト（任意）
```

---

## ⚙️ 技術スタック

| レイヤ | 技術 |
|---|---|
| **フロント** | Vue 3 · TypeScript · Vite · Element Plus · ECharts · Pinia · Vue Router |
| **バック** | Python 3.10+ · FastAPI · SQLAlchemy · pandas · numpy · pydantic |
| **AI/LLM** | OpenAI Python SDK（SiliconFlow / DeepSeek / OpenAI / Anthropic 互換） |
| **ストレージ** | SQLite（既定、752 万行 251 ms）· Doris（任意、カラム型、億行超） |
| **データソース** | Tushare Pro · AKShare · 騰訊 · 新浪 · 東方財富 · Yahoo Finance |
| **ML** | scikit-learn · lightgbm · xgboost（任意） |

---

## 🗺️ ロードマップ

- [x] MVP：データ同期 + デュアル MA / RSI / MACD / ボリンジャーのバックテスト
- [x] V0.2：マルチソース fallback + LLM 戦略解析 + スマートスクリーナー
- [x] V0.3：戦略テンプレ 13 種 + グリッド / DCA / タートル
- [x] V0.4：ビジュアルビルダー + 仮想口座 + パイプライン
- [x] V0.5：ML ラボ（LightGBM/XGBoost 上下予測）
- [ ] V0.6：資金管理（ケリー / ATR）+ 並列戦略 + ウォークフォワード最適化
- [ ] V0.7：PDF / Excel エクスポート + WebSocket リアルタイム配信
- [ ] V0.8：証券会社ペーパートレード API 連携

---

## 🤝 コントリビュート

PR / Issue 歓迎！特に：
- 新戦略テンプレ（`backend/app/strategy/templates.py`）
- 新データソース（`backend/app/data/`）
- 新規 UI ページ / コンポーネント

先に [`docs/ARCHITECTURE.ja.md`](docs/ARCHITECTURE.ja.md) をお読みください。

---

## ⚠️ 免責事項

**本プロジェクトは技術学習・研究用途のみを目的とし、投資助言を構成しません。**
- 過去のバックテスト結果は将来のリターンを保証しません
- 実取引には元本毀損リスクがあります
- 戦略ロジックを十分に理解せずに実資金へ適用しないでください

---

## 📄 ライセンス

MIT © 2026 AI-Trade-Assistant Contributors

役に立ったら ⭐ Star をお願いします！
