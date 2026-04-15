# Project Rules — StockKG

## 프로젝트 개요
주식 투자 지식 관리 서비스.
실시간 뉴스를 수집해 Temporal Knowledge Graph(TKG)로 구조화하고,
사용자 질문에 최신 맥락 기반으로 요약·답변하는 KG-RAG 시스템.

## ⚠️ 핵심 규칙

### 1. Python 환경
- **반드시 `stockkg` conda 환경을 사용할 것**
- 패키지 추가 시 반드시 `requirements.txt`도 업데이트
- 실행 예: `conda run -n stockkg python main.py`
- 새 라이브러리 설치: `conda run -n stockkg pip install <package>`

### 2. 프로젝트 구조
```
PersonalProject/
├── ingestion/        # 뉴스 수집 모듈
├── extractor/        # LLM Fact 추출
├── graph/            # Neo4j 클라이언트 + Decay 함수
├── schema/           # DB 스키마 정의
├── pipeline/         # 전체 파이프라인 오케스트레이션
├── api/              # FastAPI 서버 (Phase 2~)
├── tests/            # 단위 테스트
├── .env              # API 키 (절대 git에 커밋하지 말 것)
├── .env.example      # API 키 템플릿
├── config.py         # 중앙화된 설정 관리
├── requirements.txt  # 의존성 목록
└── AGENTS.md         # 이 파일
```

### 3. 환경 변수 / API 키
- API 키는 반드시 `.env` 파일에 저장
- 코드에 API 키를 하드코딩하지 말 것
- `.env`는 `.gitignore`에 포함

### 4. 데이터 모델 원칙 (Bitemporal)
- 모든 KG 노드·엣지는 `valid_from`, `valid_to`, `status` 속성을 가져야 함
- 사실을 삭제하지 말고, `status = SUPERSEDED`로 마킹 + `valid_to` 설정
- 출처(source_url, source_name)는 모든 팩트에 필수

### 5. 코드 스타일
- Type hints 필수 (Python 3.12)
- `pydantic` 모델로 데이터 검증
- 비동기 IO: `asyncio` / `httpx` 사용
- 로깅: `loguru` 사용 (print 금지)

## 기술 스택
| 역할 | 라이브러리 |
|------|-----------|
| KG DB | Neo4j AuraDB (`neo4j` driver) |
| LLM | Google Gemini (`google-generativeai`) |
| HTTP | `httpx`, `aiohttp` |
| RSS 파싱 | `feedparser` |
| 설정 관리 | `pydantic-settings` |
| 스케줄링 | `apscheduler` |
| 로깅 | `loguru` |
| 테스트 | `pytest`, `pytest-asyncio` |

## 주요 외부 API
| API | 용도 | 발급처 |
|-----|------|--------|
| `GEMINI_API_KEY` | LLM Fact 추출 | aistudio.google.com |
| `NEO4J_URI` | AuraDB 연결 URI | console.neo4j.io |
| `NEO4J_USERNAME` | AuraDB 사용자 | console.neo4j.io |
| `NEO4J_PASSWORD` | AuraDB 비밀번호 | console.neo4j.io |
| `DART_API_KEY` | 공시 데이터 | dart.fss.or.kr |
| `FINNHUB_API_KEY` | 뉴스 헤드라인 | finnhub.io |
