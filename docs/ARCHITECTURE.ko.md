# 아키텍처 설계 · AI-Trade-Assistant

**🌐 언어 / Language / 语言 / 言語**：[简体中文](ARCHITECTURE.md) · [English](ARCHITECTURE.en.md) · [日本語](ARCHITECTURE.ja.md) · **한국어**

> 버전: v0.5 · 최종 업데이트: 2026-07-06

이 문서는 **컨트리뷰터 · 포커** 를 대상으로 모듈 구성, 데이터 흐름, 확장 지점을 체계적으로 설명합니다. 실행만 하고 싶다면 [README.ko.md](../README.ko.md) 를 보세요.

---

## 목차

1. [설계 목표](#1-설계-목표)
2. [전체 아키텍처](#2-전체-아키텍처)
3. [핵심 모듈](#3-핵심-모듈)
4. [주요 데이터 흐름](#4-주요-데이터-흐름)
5. [스토리지 계층](#5-스토리지-계층)
6. [LLM 통합](#6-llm-통합)
7. [확장 가이드](#7-확장-가이드)
8. [성능 및 관측성](#8-성능-및-관측성)
9. [보안](#9-보안)

---

## 1. 설계 목표

| 목표 | 실현 방식 |
|---|---|
| **진입 장벽 제로** | 실행 3 명령, 오프라인 데이터 원 클릭 임포트, Tushare 고포인트 불필요 |
| **AI 우선** | LLM 이 스크리닝 의도와 전략 파싱 담당, 실패 시 규칙 템플릿으로 강등 |
| **다중 데이터 소스 회복성** | 6 개 소스를 우선순위 fallback, 단일 장애가 주 흐름에 영향 없음 |
| **확장 가능한 스토리지** | SQLite 기본 (5,800 종목 충분), Doris 선택 (억 행 대응) |
| **모듈화 및 교체 용이** | 전략, 데이터 소스, 스토리지, LLM 모두 인터페이스 + 구현, PR 편의성 |
| **전문성과 간결성** | 단일 노드 배포, K8s / 마이크로서비스 없음, `requirements.txt` 하나 |

---

## 2. 전체 아키텍처

### 2.1 계층 뷰

```
┌────────────────────── Presentation Layer ──────────────────────┐
│  Vue 3 SPA · Element Plus · ECharts · 12 pages · dark theme    │
└──────────────────────────┬─────────────────────────────────────┘
                           │ REST (JSON) via Vite proxy
┌──────────────────────────▼─────────────────────────────────────┐
│                       API Layer (FastAPI)                      │
│  stocks · strategy · backtest · screener · pipelines · ml ...  │
└──────────────────────────┬─────────────────────────────────────┘
                           │
┌──────────────────────────▼─────────────────────────────────────┐
│                       Service Layer                            │
│  ┌──────────┐ ┌────────────┐ ┌───────────┐ ┌──────────────┐    │
│  │Strategy  │ │Backtest    │ │Screener   │ │Pipeline      │    │
│  │Parser+   │ │Engine      │ │Engine     │ │Orchestrator  │    │
│  │Builtin   │ │(pandas)    │ │(SQL+Py)   │ │              │    │
│  └────┬─────┘ └────┬───────┘ └────┬──────┘ └──────┬───────┘    │
│       │            │              │                │           │
│  ┌────▼────────────▼──────────────▼────────────────▼────────┐  │
│  │                  LLM Adapter (OpenAI SDK)                │  │
│  │   strategy_llm.py · screener_llm.py · client.py          │  │
│  └────┬─────────────────────────────────────────────────────┘  │
│       │                                                        │
│  ┌────▼─────────────────────────────────────────────────────┐  │
│  │              Data Source Router                          │  │
│  │  우선도: tencent → sina → eastmoney → yahoo → akshare    │  │
│  │          → tushare (fallback, 토큰 필요)                 │  │
│  └────┬─────────────────────────────────────────────────────┘  │
└───────┼────────────────────────────────────────────────────────┘
        │
┌───────▼────────────────────────────────────────────────────────┐
│                       Storage Layer                            │
│      ┌─────────────────┐          ┌─────────────────┐          │
│      │  SQLite Store   │  or/and  │  Doris Store    │          │
│      │  (default)      │          │  (optional)     │          │
│      └─────────────────┘          └─────────────────┘          │
└────────────────────────────────────────────────────────────────┘
```

### 2.2 배포 뷰

```
┌────────────┐   HTTP :5173   ┌──────────────┐  HTTP :8000  ┌──────────┐
│  Browser   │ ─────────────► │  Vite Dev    │ ───────────► │ FastAPI  │
└────────────┘                │  (proxy)     │              │  :8000   │
                              └──────────────┘              └────┬─────┘
                                                                 │
                       ┌─────────────────────────────────────────┼──────────┐
                       │                                         │          │
                  ┌────▼──────┐                        ┌─────────▼─────┐    │
                  │ SQLite    │                        │ Data Sources  │    │
                  │ ~1.5 GB   │                        │ (HTTP APIs)   │    │
                  └───────────┘                        └───────────────┘    │
                       │                                                    │
                       └────────────────►  ┌──────────────┐  ◄──────────────┘
                                           │ LLM Provider │
                                           │ (Qwen3 etc.) │
                                           └──────────────┘
```

---

## 3. 핵심 모듈

### 3.1 백엔드 구성

```
backend/app/
├── main.py            # FastAPI 엔트리, 라우터 · CORS · startup 훅
├── config.py          # pydantic-settings, .env 읽기
├── database.py        # SQLAlchemy engine / session factory
├── models.py          # ORM (Stock / Bar / Strategy / Backtest / Account / Pipeline …)
├── schemas.py         # Pydantic I/O 스키마
│
├── api/               # HTTP 라우팅 계층
│   ├── stocks.py           # 종목 풀, K 라인, 검색, 동기화
│   ├── strategy.py         # 전략 파싱 (규칙 + LLM), CRUD
│   ├── backtest.py         # 단일 백테스트
│   ├── screener.py         # 스마트 스크리너 (parse / run / smart_run)
│   ├── accounts.py         # 가상 계정 CRUD
│   ├── pipelines.py        # 파이프라인 + 실행 + 비교
│   ├── data_ops.py         # 데이터 운영 (오프라인 임포트, 스냅샷 갱신)
│   ├── ml.py               # ML 학습 · 추론
│   ├── system.py           # 헬스체크, 설정 확인
│   └── dashboard.py        # 홈 집계
│
├── data/              # 데이터 액세스 계층
│   ├── source_router.py    # ★ 핵심: DATA_SOURCE_ORDER 로 fallback
│   ├── tencent_client.py   # 텐센트 qt.gtimg.cn (A/HK 가장 안정)
│   ├── sina_client.py      # 시나 파이낸스
│   ├── eastmoney_client.py # 둥팡차이푸 push2his
│   ├── yahoo_client.py     # Yahoo Finance
│   ├── akshare_client.py   # AKShare SDK
│   ├── tushare_client.py   # Tushare Pro HTTP
│   ├── realtime_quote.py   # 실시간 스냅샷 (PER/PBR/시총/등락)
│   ├── pools.py            # 12 개 내장 종목 풀
│   ├── index_constituents.py # 지수 구성 종목
│   └── data_service.py     # 도메인 서비스: 저장, 증분 동기화, 조회
│
├── strategy/          # 전략 계층
│   ├── parser.py           # 키워드 규칙 파서 (LLM 불필요)
│   ├── builtin.py          # 13 종 전략 시그널 생성 (pandas)
│   └── templates.py        # 내장 템플릿 & 메타
│
├── backtest/          # 백테스트 계층
│   ├── engine.py           # 다종목 등가중 (수수료/슬리피지/3 종 시그널 시맨틱)
│   └── pipeline_engine.py  # 파이프라인 오케스트레이션 (계정 × 다전략 → Runs)
│
├── screener/          # 스크리닝 계층
│   ├── engine.py           # Python 엔진 (소량 후보)
│   └── sql_engine.py       # ★ SQL 윈도우 함수 (5,800 종목 251 ms)
│
├── llm/               # LLM 어댑터 계층
│   ├── client.py           # OpenAI 호환 클라이언트 (<think> 제거 포함)
│   ├── strategy_llm.py     # 전략 프롬프트 + 후처리
│   └── screener_llm.py     # 스크리닝 의도 → 구조화 조건
│
├── ml/                # 머신러닝
│   ├── features.py         # 팩터/기술 지표 특징
│   ├── models.py           # 베이스라인 모델
│   ├── models_extra.py     # LightGBM/XGBoost/RF
│   └── registry.py         # 모델 레지스트리 + pkl 영속화
│
├── report/
│   └── generator.py        # Markdown 리포트 생성
│
├── startup_seed.py        # ★ 시작 시 샘플 자동 임포트 (data/sample/ → 빈 DB)
│
└── store/             # 스토리지 추상
    ├── base.py             # Store 인터페이스
    ├── sqlite_store.py     # SQLite 구현 (WAL/cache 최적화)
    ├── doris_store.py      # Doris 구현 (선택)
    ├── screen_sql.py       # 공통 SQL 조각 (구간 통계, 연속 하락 등)
    ├── factory.py          # 설정에 따라 Store 인스턴스 반환
    ├── migrator.py         # 버전 마이그레이션 (v0.5 신규 필드)
    └── settings.py
```

### 3.2 프런트엔드 구성

```
frontend/src/
├── main.ts / App.vue / styles.css   # 엔트리 + 글로벌 스타일
├── env.d.ts                          # TS 타입 선언
├── router/index.ts                   # 12 페이지 라우팅
├── api/index.ts                      # axios 래퍼 + I/O 타입
├── utils/
│   ├── echartsTheme.ts              # tech-dark 커스텀 테마
│   └── strategyDocs.ts              # 전략 해설 문서
├── components/
│   ├── KLineChart.vue               # ★ 전문가급 캔들 (MA/거래량/십자)
│   └── StrategyBuilder.vue          # ★ 비주얼 전략 빌더 (10+ 종)
└── views/
    ├── Dashboard.vue                # 홈
    ├── DataCenter.vue               # 데이터 센터 (K 라인)
    ├── StockPool.vue                # 종목 풀 관리
    ├── StockDetail.vue              # 종목 상세
    ├── Screener.vue                 # 스마트 스크리너
    ├── Strategy.vue                 # 전략 설정 (3 탭)
    ├── Backtest.vue                 # 퀵 백테스트
    ├── Accounts.vue                 # 가상 계정
    ├── Pipelines.vue                # 파이프라인
    ├── Compare.vue                  # 다중 계정 비교
    ├── NeuralLab.vue                # ML 랩
    └── Settings.vue                 # 설정
```

---

## 4. 주요 데이터 흐름

### 4.1 스마트 스크리너

```
사용자 입력 (자연어)
   │
   ▼
POST /api/screener/smart_run
   │
   ├─► LLM: screener_llm.parse_intent()
   │      입력: "PER<15 & 최근 5 일 연속 하락 & 시총>500 억"
   │      출력: {pool: "all_a", pe_lt: 15, range_days: 5,
   │             range_drawdown_lt: 0, market_cap_gt: 5e10}
   │
   ├─► SQL 엔진: sql_engine.run_screen()
   │      윈도우 함수로 A 주 전체 스캔 (<300 ms)
   │
   ├─► Realtime Quote: PER/PBR/시총/등락 스냅샷 보강
   │
   └─► 히트 리스트 + 히트 이유 반환
```

### 4.2 백테스트

```
사용자: 종목 + 전략 + 자금 + 구간
   │
   ▼
POST /api/backtest/run
   │
   ├─► StrategyParser (키워드 규칙, LLM 없이도 실행 가능)
   │      or LLMParser (복잡한 설명 → JSON 규칙)
   │
   ├─► Builtin.generate_signals(bars, rule)
   │      rule.type 로 dual_ma / rsi / macd / grid / dca … 로 분기
   │      signal (0/1, 0~1 비율, 또는 매수 금액) 산출
   │
   ├─► Engine.run(signals, cash, fee, slippage)
   │      일별 매칭 → 자산 곡선 + 매매 로그
   │
   ├─► 지표: 총수익/연환산/DD/샤프/승률/최대 연패
   │
   └─► Report.generate(md) → 저장 + 프런트 반환
```

### 4.3 파이프라인 (복합 백테스트)

```
Pipeline = Account × 종목 소스 × [Strategy1, Strategy2, …]

pipeline_engine.run(pipeline_id)
   │
   ├─ 종목 소스가 「선정 전략」이면 → 스크리너 먼저 실행
   │
   ├─ 각 Strategy 를 독립 Engine.run()
   │
   ├─ Strategy 마다 PipelineRun 생성 (영속)
   │
   └─ 프런트 Compare.vue 에서 다중 선택 → 정규화 곡선 오버레이
```

---

## 5. 스토리지 계층

### 5.1 추상 인터페이스 (`store/base.py`)

```python
class BaseStore(ABC):
    def upsert_stocks(self, rows) -> int: ...
    def upsert_bars(self, ts_code, rows) -> int: ...
    def query_bars(self, ts_code, start, end) -> pd.DataFrame: ...
    def screen(self, filters, pool) -> list[str]: ...
    def get_range_stats(self, codes, start, end) -> pd.DataFrame: ...
```

### 5.2 SQLite (기본)

- 파일: `backend/trade_assistant.db`
- 규모: 5,800 종목 × 약 1,300 일 = **752 만 행**, 약 1.5 GB
- 주요 튜닝:
  ```sql
  PRAGMA journal_mode = WAL;
  PRAGMA synchronous = NORMAL;
  PRAGMA cache_size = -300000;   -- 300 MB 캐시
  PRAGMA temp_store = MEMORY;
  ```
- 인덱스: 복합 유니크 `(ts_code, trade_date)` + 단일 `trade_date`
- 복잡한 윈도우 쿼리 (구간 등락 + 연속 하락 + 최대 DD) 실측 **251 ms**

### 5.3 Doris (선택)

- 적용 조건: 5,000 만 행 초과 또는 다중 사용자 고동시성
- DDL: `DUPLICATE KEY(ts_code, trade_date) DISTRIBUTED BY HASH(ts_code) BUCKETS 10`
- 원 명령: `scripts/doris.sh` (단일 노드 Doris 시작/중지)
- 전환: `store/factory.py` 가 `STORE_BACKEND=doris` 환경변수로 전환

### 5.4 주요 테이블

| 테이블 | 설명 |
|---|---|
| `stocks` | 종목 마스터 (ts_code / 이름 / 시장 / 상장일) |
| `bars` | 일봉 (ts_code / trade_date / OHLCV / 거래대금) |
| `snapshots` | 실시간 스냅샷 (PER / PBR / 시총 / 등락률) |
| `strategies` | 사용자 저장 전략 (JSON DSL) |
| `backtests` | 단발 백테스트 결과 |
| `accounts` | 가상 계정 |
| `selection_strategies` | 선정 전략 |
| `trading_strategies` | 매매 전략 |
| `pipelines` | 파이프라인 정의 |
| `pipeline_runs` | 파이프라인 내 전략별 실행 결과 |

### 5.5 내장 샘플 데이터 (`app/startup_seed.py`)

저장소에 **약 6 MB 의 샘플 데이터** (`data/sample/`) 가 내장. 40 종목 A 주 (2020 년–현재, 전방수정), 6 만 행 이상의 K 라인 포함.

**자동 시드 메커니즘**:
- `main.py` 의 `startup` 훅이 `init_db()` 이후 `seed_if_empty()` 호출
- `daily_bars` 테이블 행 수 0 → 빈 DB 로 판정 → 샘플 자동 임포트
- 기존 데이터가 있으면 스킵 (오버헤드 제로)
- 임포트 원천: `data/sample/sample_stocks.csv` + `sample_calendar.csv` + `sample_daily_qfq.csv`
- 소요 약 2 초

**설계 의도**: `git clone` → `pip install` → `uvicorn` 만으로 스크리닝 / 백테스트 / K 라인을 즉시 체험 가능. 전체 5800+ 종목 데이터가 필요하면 이메일 신청.

**샘플 빌드 스크립트**: `backend/scripts/build_sample_data.py` 가 전체 `daily_qfq.zip` 에서 40 종목 (10+ 업종) 을 추출해 단일 CSV 로 병합.

---

## 6. LLM 통합

### 6.1 클라이언트 설계 (`llm/client.py`)

```python
class LLMClient:
    def __init__(self, api_key, base_url, model):
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model

    def chat_json(self, system, user, temperature=0.1) -> dict:
        # JSON 강제 출력 + <think> 태그 제거 (추론 모델 대응)
        # 실패 시 재시도 + 온도 폴백
```

**호환 프로토콜**: 모든 OpenAI 호환 엔드포인트, 검증 완료:
- SiliconFlow (권장, Qwen3-235B / DeepSeek-V3.1)
- OpenAI (GPT-4o / GPT-4-turbo)
- DeepSeek 공식
- Anthropic (openai-compatible 게이트웨이 경유)

### 6.2 프롬프트 엔지니어링 요점

| 시나리오 | 핵심 설계 |
|---|---|
| **전략 파싱** | few-shot + 엄격 JSON 스키마 + 단위 정규화 (25 vs 0.25) |
| **스크리닝 의도** | 「오늘 날짜」 주입으로 환각 방지 + 성능 가드 (pool=all_a 이면서 장기간이면 강등) |
| **강등** | LLM 장애 → 키워드 `parser.py`; 키워드도 실패 → 예시와 함께 오류 |

### 6.3 비용 관리

- 기본 모델: `Qwen/Qwen3-235B-A22B-Instruct-2507` (1M 토큰 ~¥3)
- 전략 파싱 1 회: ~800 토큰 ≈ ¥0.002
- 스크리닝 파싱 1 회: ~1,200 토큰 ≈ ¥0.004
- 무료 대체: `Qwen/Qwen3-8B` (JSON 엄격도 다소 낮음)

---

## 7. 확장 가이드

### 7.1 전략 추가

1. `backend/app/strategy/templates.py` 에 메타 정보 추가
2. `backend/app/strategy/builtin.py` 에 `generate_XXX_signal(bars, params)` 구현
3. (선택) `backend/app/strategy/parser.py` 에 키워드 규칙
4. `frontend/src/utils/strategyDocs.ts` 에 해설
5. `frontend/src/components/StrategyBuilder.vue` 에 UI 파라미터 패널
6. 단위 테스트: `backend/tests/test_strategy_XXX.py`

### 7.2 데이터 소스 추가

1. `backend/app/data/` 에 `xxx_client.py` 신규 작성, 다음 구현:
   ```python
   def get_daily(ts_code, start, end) -> pd.DataFrame  # cols: date/open/high/low/close/vol
   ```
2. `source_router.py` fallback 순서에 등록
3. `.env.example` 에 대응 설정 추가 (토큰 필요 시)

### 7.3 API 라우트 추가

1. `backend/app/api/xxx.py` 에서 `router = APIRouter(prefix="/api/xxx")`
2. `backend/app/main.py` 에서 `app.include_router(xxx_api.router)` 등록
3. `frontend/src/api/index.ts` 에 axios 메서드 + I/O 타입 추가
4. `views/` 에 대응 페이지 추가

---

## 8. 성능 및 관측성

### 8.1 성능 베이스라인 (M1 Pro / 16 GB)

| 시나리오 | 소요 시간 |
|---|---|
| 5,800 종목 K 라인 임포트 (zip → SQLite) | 약 3 분 |
| 단일 종목 3 년 조회 | < 20 ms |
| 5,800 종목 윈도우 함수 스캔 | 251 ms |
| 단일 전략 백테스트 (3 종목 × 3 년) | < 500 ms |
| LLM 전략 파싱 (Qwen3-235B) | 3–5 초 |
| 스마트 스크리너 E2E (실시간 포함) | 20–40 초 |

### 8.2 로깅

- Python `logging` 의 DEBUG / INFO / WARNING / ERROR
- 모듈마다 `logger = logging.getLogger(__name__)`, 모듈 필터 편리
- 이후 OpenTelemetry / Sentry 통합 가능 (현재 미내장)

### 8.3 모니터링

- `/api/health` 헬스체크
- 데이터 소스 가용성: `data/source_router.py` 가 소스별 성공률 기록
- LLM 지연 · 토큰 사용량: `llm/client.py` 에 통계 훅 추가 가능

---

## 9. 보안

| 리스크 | 완화책 |
|---|---|
| **시크릿 유출** | 민감 키는 `.env` 경유, `.gitignore` 강제 배제; `config.py` 는 pydantic-settings 로 환경변수 로드, 하드코딩 금지 |
| **SQL 인젝션** | 모든 SQL 은 SQLAlchemy 파라미터화 or 명명 파라미터 `:code`; 사용자 입력 문자열 결합 금지 |
| **LLM 환각** | JSON 엄격 스키마 + 타입 검증 + 단위 정규화; 금액 등 중요 결정은 이중 확인 |
| **SSRF** | 데이터 소스 클라이언트는 도메인 화이트리스트 고정 (tencent/sina/em/yahoo/tushare 공식), 사용자 URL 미수용 |
| **역직렬화** | ML 모델 `joblib.load` 는 프로젝트 `ml_models/` 화이트리스트 pkl 로 제한 |
| **CORS** | 개발 기본값 `allow_origins=["*"]`, 배포 시 실제 도메인으로 제한 필수 |
| **백테스트 데이터 무결성** | 오프라인 데이터는 종목 리스트 + 거래 캘린더로 검증, 불량 행은 격리 테이블에 |

---

## 부록 A: 요청 예시

### A.1 스마트 스크리너

```bash
curl -X POST http://localhost:8000/api/screener/smart_run \
  -H "Content-Type: application/json" \
  -d '{
    "query": "PER 20 미만이면서 최근 5 일 하락한 테크주",
    "limit": 20
  }'
```

### A.2 퀵 백테스트

```bash
curl -X POST http://localhost:8000/api/backtest/run \
  -H "Content-Type: application/json" \
  -d '{
    "codes": ["600519.SH", "300750.SZ"],
    "start": "2023-01-01",
    "end": "2025-12-31",
    "cash": 1000000,
    "strategy": {"type": "dual_ma", "fast": 5, "slow": 20},
    "fee": 0.0003,
    "slippage": 0.001
  }'
```

---

## 부록 B: 알려진 제약

- 단일 노드 SQLite 상한 약 **1 억 행**, 초과 시 Doris 로 전환
- LLM 은 서드파티 서비스 의존, 네트워크 흔들림이 UX 에 영향 (재시도 + 규칙 폴백으로 완화)
- 백테스트 미고려: 배당권리락 (후방수정 데이터로 완화), 상하한가 미체결, T+1 은 반영
- 미내장: 옵션 / 선물, 포트폴리오 최적화 (마코위츠), 다중 팩터 모델

---

**Contributors welcome!** Issue 로 논의하거나, 해당 모듈에 직접 PR 을 올려 주세요.
