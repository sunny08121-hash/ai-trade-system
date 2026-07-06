# 🚀 AI-Trade-Assistant

**🌐 언어 / Language / 语言 / 言語**：[简体中文](README.md) · [English](README.en.md) · [日本語](README.ja.md) · **한국어**

> **AI 에게 종목 선정 · 전략 작성 · 백테스트를 맡기세요 —— "PER 20 이하이면서 계속 하락 중인 우량주 찾아줘" 한 줄에서, 자산 곡선과 리스크 지표까지 포함된 완전한 백테스트 리포트까지, 1 분 안에 완료.**

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Vue](https://img.shields.io/badge/Vue-3.4-4FC08D?logo=vue.js&logoColor=white)](https://vuejs.org)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Data](https://img.shields.io/badge/Data-5800%2B%20Stocks-orange)]()
[![LLM](https://img.shields.io/badge/LLM-Qwen3%20%2F%20DeepSeek-9333EA)]()

**개인 투자자와 퀀트 애호가를 위한 AI 정량 분석 어시스턴트**. 자연어로 매매 아이디어를 표현하면, AI 가 **종목 스크리닝 → 전략 파싱 → 과거 데이터 백테스트 → 리포트 생성** 전 과정을 자동으로 수행합니다. 다크 테크 스타일 UI 와 전문가급 캔들 차트를 제공하고, 5,800+ A 주식 오프라인 데이터셋을 내장하여 SQL 윈도우 함수로 시장 전체를 초 단위로 스캔합니다. 별도 시세 계정 불필요.

---

## ✨ 왜 이 프로젝트인가

| 기존 퀀트 도구 | AI-Trade-Assistant |
|---|---|
| Python 전략 코드 직접 작성 | 🗣️ **한 문장** 으로 전략 구성 |
| 데이터 소스 · 토큰 직접 준비 | 📦 **바로 사용 가능** 한 5,800+ 종목 오프라인 |
| 스크리닝은 SQL 로 | 🧠 **LLM 이 의도 해석** 후 필터로 변환 |
| 백테스트 = 숫자 나열 | 📊 **다크 테크 UI** + 캔들 + 자산 곡선 + Markdown 리포트 |
| 한 번에 전략 하나 | 🧬 **파이프라인**: 다중 계정 × 다중 전략 병렬 백테스트 + 비교 |
| 단일 SQLite 부족감 | ⚡ 선택적 **Doris 컬럼형 스토어**, 억 행 급 데이터 초 단위 |

### 핵심 기능

- 🎯 **스마트 스크리너** — "PER<20, 시총>1000 억, 최근 3 일 연속 하락" → 5,800 종목을 약 34 초에 스캔
- 🗣️ **자연어 전략** — 이중 이평선, RSI, MACD, 볼린저, 그리드, DCA, 터틀, N 일 브레이크아웃 등 13+ 템플릿
- 🖱️ **비주얼 전략 빌더** — 슬라이더 조작, 실시간 JSON 미리보기 + 그리드 다이어그램, 코딩 불필요
- 💰 **가상 계정 & 파이프라인 백테스트** — 공격형/균형형/보수형 계정 병렬, 여러 전략 동시 실행
- 📈 **전문가급 캔들 차트** — 캔들 + MA(5/10/20/60) + 거래량 서브플롯 + 십자 커서 + 확대, 순수 ECharts
- 🧾 **원 클릭 Markdown 리포트** — 총 수익률, 연환산, MDD, 샤프, 승률, 매매 로그, 연도별 분석
- 🔌 **다중 데이터 소스 fallback** — 텐센트 / 시나 / 둥팡차이푸 / Yahoo / AKShare / Tushare 6 개 소스
- 🧪 **머신러닝 랩** — LightGBM / XGBoost / RandomForest 등락 예측 (선택 모듈)

---

## 🖼️ UI 미리보기

> 다크 테크 미학 · 상승 초록 / 하락 빨강 · 글래스모피즘 · 네온 강조.

| 페이지 | 기능 |
|---|---|
| **대시보드** | 12 개 종목풀 개요 + 4 단계 온보딩 |
| **데이터 센터** | 왼쪽 종목 리스트, 오른쪽 전문가급 캔들 차트 |
| **스크리너** | 자연어 입력 → LLM 파싱 → 시장 전체 SQL 스캔 → 히트 리스트 |
| **전략 설정** | 3 탭: 비주얼 빌더 / 자연어 / 템플릿 라이브러리 |
| **퀵 백테스트** | 종목 × 기간 × 자금 × 전략 → 자산 곡선 + 6 KPI + 리포트 |
| **가상 계정** | 공격형 / 균형형 / 보수형 3 프리셋, 색상 구분 |
| **파이프라인** | 계정 + 선정 전략 + 매매 전략 → 원 클릭 실행 |
| **비교** | 정규화 자산 곡선 오버레이 + KPI 비교표 |

---

## 🚀 빠른 시작 (3 분 안에 실행)

### 사전 요구
- Python 3.10+
- Node.js 18+
- (선택) LLM API 키 — 스마트 스크리너 & 전략 파싱용. 추천: [SiliconFlow](https://cloud.siliconflow.cn/) (Qwen3 / DeepSeek, 매우 저렴)

### 1️⃣ 클론

```bash
git clone https://github.com/<your-name>/AI-Trade-Assistant.git
cd AI-Trade-Assistant
```

### 2️⃣ 데이터 준비

#### 🎁 즉시 사용: 내장 샘플 데이터 (신청 불필요)

저장소에 **약 6 MB 의 샘플 데이터** (`data/sample/`) 가 내장되어 있습니다. **40 종목 A 주** (은행 / 주류 / 신에너지 / 반도체 / 제약 / 군수 등 10+ 업종) 의 2020 년 이후 일봉 (전방수정), 총 **6 만 행 이상의 K 라인** 을 포함합니다.

백엔드 최초 실행 시 **자동 감지**: 데이터베이스가 비어 있으면 `init_db()` 이후 자동으로 샘플을 임포트합니다 (약 2 초). 로그에 `🌱 检测到空数据库，开始加载内置样本数据` 가 출력됩니다. 임포트 후 즉시 스크리닝 / 백테스트 / K 라인 차트를 체험할 수 있습니다.

> 💡 샘플은 `data/sample/` 에 있습니다 (`.gitignore` 화이트리스트). `git clone` 후 이미 존재하며 추가 조치 불필요.

#### 📦 전체 데이터 (선택, 5800+ 종목 전 A 주)

`data/` 는 5,800+ A 주식의 오프라인 K 라인 데이터를 저장하는 폴더입니다 (zip 9 개: 일/주/월봉 × 무수정/전방수정/후방수정 + 개별 종목 CSV + 상장폐지, **총 약 1.9 GB**).

> 📦 **데이터는 저장소에 포함되지 않습니다**: 총 ≈ 1.9 GB, 최대 단일 파일 483 MB — GitHub 100 MB 제한 초과. `data/*.zip` 과 `data/*.csv` 는 gitignore 처리.
>
> 📮 **데이터팩이 필요하면**: **854505315@qq.com** 으로 GitHub ID 와 사용 목적 (연구용, 상업 재배포 금지) 을 명시해 이메일 주세요.
>
> 🔄 **이메일을 기다리기 싫다면**: 백엔드 실행 후 "데이터 센터" 페이지에서 온디맨드로 취득 (텐센트 / 시나 / 둥팡차이푸 fallback, 초 단위). 또는 Tushare 토큰 설정 후 내장 스크립트로 증분 동기화.

#### 📁 디렉터리 규칙

데이터팩을 받은 뒤 `data/` 에 압축 해제하면 다음 구조가 됩니다:

```
data/
├── 股票列表.csv          # 메타: ts_code / 이름 / 업종 / 상장일 …
├── 交易日历.csv          # A 주 거래일 캘린더 (SSE / SZSE / BSE)
├── daily.zip             # 일봉 · 무수정
├── daily_qfq.zip         # 일봉 · 전방수정   ⭐ 백테스트 권장
├── daily_hfq.zip         # 일봉 · 후방수정   (팩터 연구)
├── weekly.zip / weekly_qfq.zip / weekly_hfq.zip
├── monthly.zip / monthly_qfq.zip / monthly_hfq.zip
├── 个股_daily.zip        # 종목마다 CSV 하나로 패킹
└── 退市股票/             # 상장폐지 종목 아카이브 (선택)
```

> 참고: 파일명에 중국어가 사용됩니다 —— `股票列表.csv` = *종목 리스트*, `交易日历.csv` = *거래 캘린더*, `个股_daily.zip` = *개별 종목 일봉*, `退市股票` = *상장폐지 종목*. 임포트 스크립트가 정확한 이름에 의존하므로 이름을 바꾸지 마세요.

#### 📊 데이터 포맷

**각 K 라인 zip 안**에는 UTF-8 CSV 여러 개가 들어 있고, 파일명은 `600519_daily.csv` / `000001_daily_qfq.csv` 형식입니다. **12 개 컬럼(중국어 헤더)**:

| 컬럼 | 타입 | 의미 |
|---|---|---|
| `日期`(date) | `YYYY-MM-DD` 또는 `YYYYMMDD` | 거래일 |
| `开盘` / `收盘` / `最高` / `最低`(open/close/high/low) | float | OHLC (수정 유형별) |
| `涨跌额`(change) / `涨跌幅`(pct_chg) | float | 전일 대비 |
| `振幅`(amplitude) / `换手率`(turnover) | float | % |
| `成交量`(volume) | float | 계약수 (A 주) |
| `成交额`(amount) | float | 위안 |

임포터는 파일명 앞 6 자리 숫자로 시장 접미사를 자동 판별 (`6/9→.SH`, `4/8→.BJ`, 그 외 `→.SZ`) 하고 `daily_bars / weekly_bars / monthly_bars` 에 저장하며 `adj_type ∈ {none, qfq, hfq}` 컬럼으로 구분합니다. 스키마 상세: [`backend/app/models.py`](backend/app/models.py).

#### 🗄️ 로컬 DB 로 임포트

압축 해제 불필요 — 스크립트가 zip 을 직접 읽습니다. **권장 순서: 메타 → K 라인 → 상장폐지**:

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# ① 메타 (종목 리스트 + 거래 캘린더) —— 초 단위
python scripts/import_offline.py meta --data-dir ../data

# ② 일봉 전방수정 (백테스트 최다 사용) —— 약 3 분, 752 만 행
python scripts/import_offline.py bars --kind daily   --adj qfq --zip ../data/daily_qfq.zip --start 20200101

# ③ 주봉 / 월봉 (선택, 중장기 연구)
python scripts/import_offline.py bars --kind weekly  --adj qfq --zip ../data/weekly_qfq.zip  --start 20200101
python scripts/import_offline.py bars --kind monthly --adj qfq --zip ../data/monthly_qfq.zip --start 20200101

# ④ 상장폐지 아카이브 (선택, 생존 편향 연구)
python scripts/import_offline.py delisted --data-dir ../data
```

**인자**:
- `--kind` : `daily` / `weekly` / `monthly`
- `--adj`  : `none` / `qfq`(전방수정) / `hfq`(후방수정)
- `--start`: 시작일(`YYYYMMDD`), 그 이전 행은 스킵
- `--limit N` : 앞 N 종목만 (스모크 테스트용)
- `--skip-existing` : 증분 — 이미 100 행 이상 있는 종목은 스킵

완료 후 `backend/trade_assistant.db` (약 1.5 GB SQLite) 가 생성됩니다. 이제 백엔드를 시작하세요.

### 3️⃣ 환경 변수 설정

```bash
cd backend
cp .env.example .env
# 편집기로 입력:
#   TUSHARE_TOKEN=xxx    (온라인 데이터 취득용, 오프라인만 쓸 거면 비워도 됨)
#   LLM_API_KEY=sk-xxx   (스마트 스크리너 / 전략 파싱 활성화)
```

### 4️⃣ 백엔드 실행

```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

- API 루트: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`

### 5️⃣ 프런트엔드 실행

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173 열림
```

브라우저에서 `http://localhost:5173` 접속, 시작! 🎉

---

## 🎬 사용 예시

### 예시 1: 한 줄 스마트 스크리닝

「스크리너」페이지에서 입력:
```
PER 15 미만, 시총 500 억 초과, 최근 5 거래일 연속 하락한 종목 찾아줘
```
LLM 파싱 → 5,800 종목을 SQL 윈도우 함수로 스캔 → 히트 리스트 (약 30 초).

### 예시 2: 자연어 전략

「전략 설정」페이지에서 입력:
```
5 일 이평선이 20 일 이평선을 상향 돌파하면 매수, 하향 이탈하면 매도
```
구조화 규칙 자동 생성 → 그대로 백테스트로.

### 예시 3: 다중 전략 파이프라인

「파이프라인」페이지에서 설정:
- 계정: **공격형 A** (100 만, 90% 포지션)
- 종목 소스: **스크리너** (저 PER 우량주)
- 매매 전략: **이중 MA 5/20** + **터틀 20/10** + **그리드 ±10%**

원 클릭 실행 → 자산 곡선 3 개 나란히 비교 → 현재 시장에 최적 전략 발견.

---

## 🏗️ 아키텍처 개요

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

📖 **상세 아키텍처**: [`docs/ARCHITECTURE.ko.md`](docs/ARCHITECTURE.ko.md)

---

## 📂 디렉터리 구조

```
AI-Trade-Assistant/
├── README.md / README.en.md / README.ja.md / README.ko.md
├── docs/
│   └── ARCHITECTURE.md (+ .en / .ja / .ko)   # 아키텍처, 4 개 언어
├── backend/                     # Python + FastAPI
│   ├── app/
│   │   ├── main.py             # FastAPI 엔트리
│   │   ├── api/                # 11 개 라우터
│   │   ├── data/               # 6 개 데이터 소스 어댑터 + 라우터
│   │   ├── strategy/           # 파서 / 내장 템플릿 / 시그널 생성
│   │   ├── backtest/           # 백테스트 + 파이프라인 엔진
│   │   ├── screener/           # SQL & Python 이중 엔진
│   │   ├── llm/                # LLM 클라이언트 + 프롬프트 엔지니어링
│   │   ├── ml/                 # ML 특성 & 모델
│   │   ├── report/             # Markdown 리포트 생성
│   │   ├── startup_seed.py     # 시작 시 샘플 자동 임포트
│   │   └── store/              # SQLite / Doris 스토리지 추상
│   ├── scripts/
│   │   ├── import_offline.py   # zip → SQLite 임포트
│   │   ├── build_sample_data.py # 내장 샘플 데이터셋 구축
│   │   ├── build_factors.py    # 팩터 빌드
│   │   └── refresh_snapshot.py # 실시간 스냅샷 갱신
│   ├── requirements.txt
│   └── .env.example
├── frontend/                    # Vue 3 + TS + Element Plus
│   ├── src/
│   │   ├── views/              # 12 페이지
│   │   ├── components/         # KLineChart / StrategyBuilder
│   │   ├── api/index.ts        # axios + 타입 정의
│   │   ├── router/index.ts
│   │   └── utils/              # ECharts 테마 / 전략 문서
│   ├── package.json
│   └── vite.config.ts
├── data/                        # 오프라인 데이터 폴더 (zip 커밋 안 함, 이메일 신청)
│   ├── README.md               # 데이터 포맷 & 임포트 가이드
│   └── sample/                 # 🎁 내장 샘플 (~6 MB, 40 종목, 커밋됨)
└── scripts/
    └── doris.sh                # 선택적 Doris 실행 스크립트
```

---

## ⚙️ 기술 스택

| 계층 | 기술 |
|---|---|
| **프런트** | Vue 3 · TypeScript · Vite · Element Plus · ECharts · Pinia · Vue Router |
| **백엔드** | Python 3.10+ · FastAPI · SQLAlchemy · pandas · numpy · pydantic |
| **AI/LLM** | OpenAI Python SDK (SiliconFlow / DeepSeek / OpenAI / Anthropic 호환) |
| **스토리지** | SQLite (기본, 752 만 행 251 ms) · Doris (선택, 컬럼형, 억 행 이상) |
| **데이터 소스** | Tushare Pro · AKShare · 텐센트 · 시나 · 둥팡차이푸 · Yahoo Finance |
| **ML** | scikit-learn · lightgbm · xgboost (선택) |

---

## 🗺️ 로드맵

- [x] MVP: 데이터 동기화 + 이중 MA / RSI / MACD / 볼린저 백테스트
- [x] V0.2: 다중 소스 fallback + LLM 전략 파싱 + 스마트 스크리너
- [x] V0.3: 전략 템플릿 13 종 + 그리드 / DCA / 터틀
- [x] V0.4: 비주얼 빌더 + 가상 계정 + 파이프라인
- [x] V0.5: ML 랩 (LightGBM/XGBoost 등락 예측)
- [ ] V0.6: 자금 관리 (켈리 / ATR) + 병렬 전략 + 워크포워드 최적화
- [ ] V0.7: PDF / Excel 리포트 내보내기 + WebSocket 실시간 푸시
- [ ] V0.8: 증권사 페이퍼트레이딩 API 연동

---

## 🤝 기여

PR / 이슈 환영! 특히:
- 신규 전략 템플릿 (`backend/app/strategy/templates.py`)
- 신규 데이터 소스 어댑터 (`backend/app/data/`)
- 신규 UI 페이지 / 컴포넌트

먼저 [`docs/ARCHITECTURE.ko.md`](docs/ARCHITECTURE.ko.md) 을 읽어 모듈 경계를 이해해 주세요.

---

## ⚠️ 면책 조항

**본 프로젝트는 기술 학습 및 연구 목적으로만 사용되며, 투자 조언을 구성하지 않습니다.**
- 과거 백테스트 결과는 미래 수익을 보장하지 않습니다
- 실전 매매에는 원금 손실 위험이 있습니다
- 전략 로직을 충분히 이해하지 않은 상태에서 실자금에 적용하지 마세요

---

## 📄 라이선스

MIT © 2026 AI-Trade-Assistant Contributors

프로젝트가 도움이 되었다면 ⭐ Star 부탁드려요!
