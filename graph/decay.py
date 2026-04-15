"""
graph/decay.py — 시간적 감쇠(Temporal Decay) 함수
지식 유형별 반감기를 기반으로 relevance 점수를 계산합니다.
"""
import math
from datetime import datetime, timezone
from typing import Optional

from schema.models import KnowledgeType


# ──────────────────────────────────────────────
# 지식 유형별 반감기 (일 단위)
# ──────────────────────────────────────────────

HALF_LIFE_DAYS: dict[KnowledgeType, float] = {
    KnowledgeType.REALTIME_PRICE:      0.003,   # ~5분
    KnowledgeType.SHORT_TERM_NEWS:     2.0,     # 2일
    KnowledgeType.EARNINGS:            90.0,    # 한 분기
    KnowledgeType.STRATEGY_MGMT:      270.0,   # 9개월
    KnowledgeType.INDUSTRY_STRUCTURE:  365.0,   # 1년
    KnowledgeType.REGULATORY:         9999.0,  # 명시적 갱신 전까지 유지
}


def compute_decay_score(
    knowledge_type: KnowledgeType,
    published_at: datetime,
    confidence: float = 1.0,
    reference_time: Optional[datetime] = None,
) -> float:
    """
    감쇠 점수 계산:
        score = confidence × exp(-λ × days_elapsed)
        λ = ln(2) / half_life_days

    Returns:
        0.0 ~ 1.0 사이의 relevance 점수
    """
    if reference_time is None:
        reference_time = datetime.now(timezone.utc)

    # 타임존 정규화
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    if reference_time.tzinfo is None:
        reference_time = reference_time.replace(tzinfo=timezone.utc)

    days_elapsed = max(0.0, (reference_time - published_at).total_seconds() / 86400)
    half_life = HALF_LIFE_DAYS.get(knowledge_type, 30.0)
    lam = math.log(2) / half_life
    score = confidence * math.exp(-lam * days_elapsed)
    return round(min(1.0, max(0.0, score)), 4)


def get_decay_label(score: float) -> str:
    """점수를 사람이 읽기 좋은 라벨로 변환"""
    if score >= 0.7:
        return "🟢 최신"
    elif score >= 0.3:
        return "🟡 다소 오래됨"
    elif score >= 0.1:
        return "🟠 오래됨"
    else:
        return "🔴 outdated"


def enrich_facts_with_decay(facts: list[dict]) -> list[dict]:
    """
    get_active_facts()로 조회한 팩트 목록에
    decay_score와 decay_label을 추가합니다.
    """
    enriched = []
    for fact in facts:
        knowledge_type = KnowledgeType(fact.get("knowledge_type", "SHORT_TERM_NEWS"))
        published_at_raw = fact.get("published_at")

        if published_at_raw:
            # SQLite에서 str로 오는 경우 → datetime 변환
            if isinstance(published_at_raw, str):
                try:
                    from dateutil import parser as dateutil_parser
                    published_at = dateutil_parser.parse(published_at_raw)
                    if published_at.tzinfo is None:
                        published_at = published_at.replace(tzinfo=timezone.utc)
                except Exception:
                    published_at = datetime.now(timezone.utc)
            # Neo4j DateTime 객체 → Python datetime 처리 (레거시 호환)
            elif hasattr(published_at_raw, "to_native"):
                published_at = published_at_raw.to_native()
            else:
                published_at = published_at_raw
        else:
            published_at = datetime.now(timezone.utc)

        score = compute_decay_score(
            knowledge_type=knowledge_type,
            published_at=published_at,
            confidence=fact.get("confidence", 0.8),
        )
        enriched.append({
            **fact,
            "decay_score": score,
            "decay_label": get_decay_label(score),
        })

    # decay 점수 내림차순 정렬
    enriched.sort(key=lambda x: x["decay_score"], reverse=True)
    return enriched
