# StockKG — Temporal Knowledge Graph RAG for Stock Investment

실시간 금융 뉴스를 수집하여 **Bitemporal Knowledge Graph**로 구조화하고,  
사용자 질문에 **최신 맥락 기반으로 요약·답변**하는 **KG-RAG 시스템**입니다.

---

## 📌 프로젝트 개요

```
뉴스 수집 (RSS / Finnhub) 
    → LLM Fact 추출 (Gemini) 
    → Entity Resolution 
    → Bitemporal KG 저장 (SQLite) 
    → Temporal Decay 기반 KG-RAG 
    → FastAPI 서버로 질의응답
```

### 핵심 특징
- **Bitemporal 모델**: 사실이 바뀌어도 삭제 없이 `SUPERSEDED`로 이력 보존
- **Temporal Decay**: 정보의 경과 시간·유형별 반감기를 계산해 최신 팩트를 우선 활용
- **로컬 경량 DB**: 클라우드 Neo4j 없이 SQLite로 완전 로컬 실행 가능
- **RAG 질의응답**: KG 최신 팩트를 컨텍스트로 Gemini에게 넘겨 hallucination 최소화

---

## 🏗️ 프로젝트 구조

```
PersonalProject/
├── ingestion/            # 뉴스 수집 모듈
│   ├── rss_collector.py      # 한국경제, 매경, 연합뉴스 등 RSS 피드 수집
│   ├── finnhub_collector.py  # Finnhub 일반 / 종목별 타겟 뉴스 수집
│   └── dart_collector.py     # DART 공시 수집 (API 발급 후 활성화)
├── extractor/            # LLM Fact 추출
│   ├── fact_extractor.py     # Gemini 기반 Atomic Fact 추출기
│   ├── entity_resolver.py    # 기업 엔티티 해석 (퍼지 매칭 + 화이트리스트)
│   └── prompts.py            # Fact 추출용 프롬프트 & 퓨샷 예시
├── graph/                # 그래프 클라이언트 + Decay
│   ├── graph_client.py       # SQLite CRUD (Company, Fact, News 테이블)
│   └── decay.py              # 지식 유형별 반감기 기반 Temporal Decay 계산
├── schema/               # DB 스키마 정의
│   ├── init_schema.py        # SQLite 테이블·인덱스 초기화
│   └── models.py             # Pydantic 데이터 모델 (AtomicFact, RawNewsItem …)
├── pipeline/             # 전체 파이프라인 오케스트레이션
│   └── runner.py             # 수집 → 중복제거 → 추출 → 해석 → 저장
├── api/                  # FastAPI 서버 (Phase 2)
│   ├── main.py               # REST API 엔드포인트
│   └── rag_engine.py         # Temporal KG-RAG 질의 엔진
├── dashboard.py          # Streamlit 모니터링 대시보드
├── main.py               # 파이프라인 실행 진입점 (--once / --schedule)
├── config.py             # 중앙화된 설정 관리 (pydantic-settings)
├── requirements.txt      # 의존성 목록
├── .env.example          # 환경변수 템플릿
└── AGENTS.md             # 프로젝트 핵심 규칙
```

---

## ⚙️ 기술 스택

| 역할 | 라이브러리 |
|---|---|
| KG DB | SQLite (로컬) — `data/stockkg.db` |
| LLM | Google Gemini (`google-generativeai`) |
| API 서버 | FastAPI + Uvicorn |
| HTTP | `httpx`, `aiohttp` |
| RSS 파싱 | `feedparser` |
| 설정 관리 | `pydantic-settings` |
| 스케줄링 | `apscheduler` |
| 로깅 | `loguru` |
| 모니터링 | `streamlit`, `pyvis` |
| 테스트 | `pytest`, `pytest-asyncio` |

### 지원 데이터 소스

| 소스 | 대상 | 상태 |
|---|---|---|
| 한국경제·매경·연합뉴스 RSS | 한국 경제 뉴스 | ✅ 활성 |
| Finnhub (일반) | 글로벌 시장 뉴스 | ✅ 활성 |
| Finnhub (종목별 타겟) | AAPL, NVDA, GOOGL, MSFT, META, AMZN, TSM | ✅ 활성 |
| DART 공시 | 한국 주요 기업 공시 | ⏳ API 발급 후 활성화 예정 |

---

## 🚀 시작하기

### 1. 환경 설정

```bash
# conda 환경 생성 및 활성화
conda create -n stockkg python=3.12
conda activate stockkg

# 의존성 설치
pip install -r requirements.txt
```

### 2. 환경변수 설정

```bash
# .env.example을 복사해 .env 생성
cp .env.example .env
```

`.env` 파일을 아래와 같이 채워주세요:

```env
GEMINI_API_KEY=your_gemini_api_key_here
FINNHUB_API_KEY=your_finnhub_api_key_here
DART_API_KEY=                        # 선택사항 (추후 활성화)
```

| API | 발급처 | 필수 여부 |
|---|---|---|
| `GEMINI_API_KEY` | [aistudio.google.com](https://aistudio.google.com) | ✅ 필수 |
| `FINNHUB_API_KEY` | [finnhub.io/register](https://finnhub.io/register) | 권장 (없으면 RSS만 수집) |
| `DART_API_KEY` | [dart.fss.or.kr](https://dart.fss.or.kr) | 선택 |

### 3. DB 스키마 초기화

```bash
conda run -n stockkg python schema/init_schema.py
```

---

## 🔄 파이프라인 실행

### 단발 실행 (수동 1회 업데이트)

```bash
conda run -n stockkg python main.py --once --max-news 50
```

### 스케줄 모드 (15분 간격 자동 수집)

```bash
conda run -n stockkg python main.py --schedule
```

**파이프라인 5단계:**
1. **수집**: RSS + Finnhub 일반 + Finnhub 타겟 종목 + DART
2. **중복 제거**: URL 해시 기반, 이미 처리된 뉴스 스킵
3. **Fact 추출**: Gemini가 `(주어, 관계, 목적어)` 형태의 Atomic Fact 추출
4. **Entity 해석**: 퍼지 매칭으로 추출 기업명을 내부 노드 ID로 정규화
5. **KG 저장**: 새 Fact는 `ACTIVE`로 삽입, 기존 동일 Fact는 `SUPERSEDED`로 자동 이력화

---

## 🌐 FastAPI 서버 실행 & 사용

### 서버 실행

```bash
conda run -n stockkg uvicorn api.main:app --host 127.0.0.1 --port 8001
```

### Swagger UI로 인터랙티브 테스트

브라우저에서 **http://127.0.0.1:8001/docs** 접속

### API 엔드포인트

| Method | Path | 설명 |
|---|---|---|
| `GET` | `/health` | 서버 상태 확인 |
| `GET` | `/stats` | DB 통계 (기업 수, 팩트 수, 뉴스 수) |
| `GET` | `/companies/{ticker}/facts` | 특정 기업의 ACTIVE 팩트 + Decay 점수 목록 |
| `POST` | `/ask` | **KG-RAG 질의응답** ← 핵심 기능 |

### `/ask` 사용 예시

```bash
# curl 예시
curl -X POST http://127.0.0.1:8001/ask \
  -H "Content-Type: application/json" \
  -d '{"ticker": "NASDAQ:AAPL", "query": "애플의 최근 동향과 투자 포인트를 요약해줘", "top_k": 20}'
```

```python
# Python 예시
import httpx

response = httpx.post(
    "http://127.0.0.1:8001/ask",
    json={
        "ticker": "NASDAQ:META",
        "query": "Meta의 최근 사업 동향과 리스크를 분석해줘"
    },
    timeout=60.0
)
print(response.json()["answer"])
```

**지원 종목 티커 예시:**

| 기업 | ticker |
|---|---|
| 삼성전자 | `KRX:005930` |
| SK하이닉스 | `KRX:000660` |
| NAVER | `KRX:035420` |
| Apple | `NASDAQ:AAPL` |
| NVIDIA | `NASDAQ:NVDA` |
| Microsoft | `NASDAQ:MSFT` |
| Meta | `NASDAQ:META` |
| Amazon | `NASDAQ:AMZN` |
| Alphabet/Google | `NASDAQ:GOOGL` |
| TSMC | `NYSE:TSM` |

---

## 📊 대시보드 (Streamlit)

수집된 데이터를 시각적으로 모니터링할 수 있는 대시보드입니다.

```bash
conda run -n stockkg streamlit run dashboard.py
```

브라우저에서 **http://localhost:8501** 접속

- **테이블 데이터 조회**: Company / Fact / News 테이블 직접 열람
- **Knowledge Graph 시각화**: PyVis로 노드(기업)와 엣지(팩트)를 인터랙티브 그래프로 렌더링
- **최신 뉴스 목록**: DB에 저장된 최신 뉴스 확인

---

## 🧠 핵심 개념: Bitemporal + Temporal Decay

### Bitemporal 데이터 모델

모든 팩트(Fact)는 두 가지 시간 축을 가집니다:
- **Valid Time**: 현실 세계에서 사실이 유효한 기간 (`valid_from` ~ `valid_to`)
- **Transaction Time**: 시스템에 기록된 시간 (`collected_at`)

기존 정보가 업데이트되면 **삭제하지 않고** `status = SUPERSEDED`로 마킹합니다:

```
[새 뉴스 입력]
  ↓
기존 ACTIVE 팩트 → status: SUPERSEDED, valid_to: 현재시각
새 팩트 → status: ACTIVE, valid_from: 현재시각
```

### Temporal Decay 반감기

지식 유형별로 정보의 신선도가 다릅니다:

| 지식 유형 | 반감기 | 예시 |
|---|---|---|
| `REALTIME_PRICE` | ~5분 | 주가 |
| `SHORT_TERM_NEWS` | 2일 | 경영진 발언, 단기 이슈 |
| `EARNINGS` | 90일 (1분기) | 실적 발표 |
| `STRATEGY_MGMT` | 270일 | 사업 전략, M&A |
| `INDUSTRY_STRUCTURE` | 365일 | 산업 구조 |
| `REGULATORY` | 무한 | 규제, 법적 지위 |

RAG 질의 시, 각 팩트에 `decay_score = confidence × exp(-λ × days_elapsed)` 를 계산해 최신 팩트를 우선 프롬프트에 포함시킵니다.

---

## 📋 데이터 스키마 (SQLite)

```sql
-- 기업 노드
Company (node_id PK, name, ticker, market, sector, industry, valid_from, valid_to, status)

-- 팩트 엣지 (Bitemporal)
Fact (edge_id PK, subject_id FK, predicate, object_value, period,
      knowledge_type, confidence, source_url, source_name, published_at,
      valid_from, valid_to, status, superseded_by)

-- 뉴스 원본 (중복 방지)
News (url_hash PK, url, title, content, summary, source_name, published_at, collected_at, is_new)

-- 이벤트 노드 (확장용)
Event (node_id PK, event_type, description, event_date, valid_from, valid_to, status)
```

---

## 🔮 Phase 3 로드맵

- [ ] **DART 공시 연동 정식 활성화** (한국 기업 고품질 팩트 확보)
- [ ] **모순 감지 (Contradiction Detection)**: 새 팩트와 기존 팩트 충돌 시 경고
- [ ] **동적 엔티티 등록**: 공식 종목코드 기반으로 새 기업 자동 화이트리스트 추가
- [ ] **스트리밍 응답**: FastAPI SSE 기반 실시간 답변 스트리밍
- [ ] **포트폴리오 요약**: 여러 종목을 한 번에 질의하는 배치 RAG

---

## ⚠️ 주의사항

- `.env` 파일은 절대 git에 커밋하지 마세요 (`.gitignore` 처리됨)
- `data/stockkg.db` (DB 파일)는 git에서 제외됩니다 (`.gitignore` 처리됨)
- 반드시 `stockkg` conda 환경을 사용하세요
