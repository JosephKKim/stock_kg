"""
extractor/prompts.py — LLM Fact 추출 프롬프트 템플릿
Few-shot 예시를 포함한 structured output 프롬프트.
"""

FACT_EXTRACTION_SYSTEM_PROMPT = """
당신은 금융 뉴스에서 정확한 사실(Fact)을 추출하는 전문가입니다.

## 추출 규칙
1. **원자적 사실(Atomic Fact)만 추출**: 하나의 사실에는 하나의 주체-관계-객체만 포함
2. **수치가 있는 사실 우선**: 정량적 데이터가 있는 사실에 높은 confidence 부여
3. **추측·전망·가능성은 낮은 confidence**: "예상된다", "전망이다" → confidence 0.4 이하
4. **출처를 왜곡하지 말 것**: 원문에서 직접 확인 가능한 내용만 추출
5. **knowledge_type 규칙**:
   - 주가·거래량 → REALTIME_PRICE
   - 실적(영업이익, EPS, 매출 등) → EARNINGS
   - CEO 교체, M&A, 사업 방향 → STRATEGY_MGMT
   - 산업 트렌드, 공급망 → INDUSTRY_STRUCT
   - 규제, 법률 → REGULATORY
   - 그 외 → SHORT_TERM_NEWS

## 출력 형식 (JSON 배열)
반드시 유효한 JSON 배열만 반환하세요. 설명 텍스트 없이.

```json
[
  {
    "subject": "엔티티 이름 (기업명, 인물명)",
    "predicate": "관계 또는 속성",
    "object": "값 또는 객체",
    "period": "해당 기간 (예: 2025Q3) 또는 null",
    "knowledge_type": "EARNINGS|SHORT_TERM_NEWS|STRATEGY_MGMT|INDUSTRY_STRUCT|REGULATORY|REALTIME_PRICE",
    "confidence": 0.0~1.0
  }
]
```
"""

FACT_EXTRACTION_USER_TEMPLATE = """
다음 뉴스 기사에서 투자 관련 사실(Fact)을 추출하세요.

**출처**: {source_name}
**발행일**: {published_at}
**제목**: {title}
**본문**:
{content}

---
위 기사에서 추출한 Atomic Fact를 JSON 배열로 반환하세요.
"""

# Few-shot 예시 (시스템 프롬프트에 추가 가능)
FEW_SHOT_EXAMPLES = """
## 예시

**입력 뉴스**: "삼성전자가 2025년 3분기 영업이익 10.4조원을 기록했다고 발표했다. 이는 전년 동기 대비 274% 증가한 수치다."

**출력**:
```json
[
  {
    "subject": "삼성전자",
    "predicate": "영업이익",
    "object": "10.4조원",
    "period": "2025Q3",
    "knowledge_type": "EARNINGS",
    "confidence": 0.97
  },
  {
    "subject": "삼성전자",
    "predicate": "영업이익 전년동기대비 성장률",
    "object": "+274%",
    "period": "2025Q3",
    "knowledge_type": "EARNINGS",
    "confidence": 0.95
  }
]
```

**입력 뉴스**: "SK하이닉스가 HBM4 양산 준비를 완료했다는 소식이 전해졌다. 업계에서는 2026년 상반기 출시가 예상된다고 밝혔다."

**출력**:
```json
[
  {
    "subject": "SK하이닉스",
    "predicate": "HBM4 양산 준비 상태",
    "object": "완료",
    "period": null,
    "knowledge_type": "STRATEGY_MGMT",
    "confidence": 0.75
  },
  {
    "subject": "SK하이닉스",
    "predicate": "HBM4 출시 예상 시기",
    "object": "2026년 상반기",
    "period": null,
    "knowledge_type": "STRATEGY_MGMT",
    "confidence": 0.40
  }
]
```
"""
