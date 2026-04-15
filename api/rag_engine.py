"""
api/rag_engine.py — KG-RAG 핵심 질의 엔진
SQLite에 쌓인 Bitemporal Fact를 시간 감쇠(Decay) 점수로 정렬하고,
Gemini LLM을 통해 사용자 질의에 대한 최신 맥락 기반 답변을 생성합니다.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

import google.generativeai as genai
from loguru import logger

from config import settings
from graph.decay import enrich_facts_with_decay, get_decay_label
from graph.graph_client import GraphClient
from schema.models import KnowledgeType


# ─────────────────────────────────────────────────────
# Gemini 초기화
# ─────────────────────────────────────────────────────

genai.configure(api_key=settings.gemini_api_key)
_model = genai.GenerativeModel(settings.gemini_model)


# ─────────────────────────────────────────────────────
# 내부 헬퍼
# ─────────────────────────────────────────────────────

def _build_context_block(facts: list[dict], top_k: int = 20) -> str:
    """
    Decay 점수 상위 top_k 개의 팩트를 LLM 프롬프트용 텍스트 블록으로 변환합니다.
    """
    enriched = enrich_facts_with_decay(facts)
    top_facts = enriched[:top_k]

    if not top_facts:
        return "(현재 해당 기업에 대한 ACTIVE 팩트가 없습니다.)"

    lines = []
    for f in top_facts:
        published_str = f.get("published_at") or "날짜 미상"
        label = f.get("decay_label", "")
        score = f.get("decay_score", 0.0)
        lines.append(
            f"- [{label} | 신뢰도 {score:.2f}] "
            f"{f['predicate']}: {f['object_value']} "
            f"(출처: {f.get('source_name','알 수 없음')}, {published_str})"
        )

    return "\n".join(lines)


def _build_system_prompt(ticker: str, context_block: str) -> str:
    """RAG 시스템 프롬프트 생성"""
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return f"""당신은 주식 투자 분석 전문가 AI입니다.
아래에 실시간으로 수집·업데이트된 Knowledge Graph의 팩트 데이터가 제공됩니다.

[분석 대상 기업 ID]: {ticker}
[현재 시각]: {now_str}

[KG 팩트 데이터 (시간 감쇠 점수 내림차순 — 최신 정보일수록 높은 점수)]
{context_block}

---
지침:
1. 위 KG 팩트 데이터를 최우선 근거로 삼아 답변하세요.
2. 🟢 최신 팩트를 가장 중요하게 다루고, 🔴 outdated 팩트는 참고만 하되 주의 문구를 붙이세요.
3. 팩트에 없는 내용에 대해서는 "현재 데이터에 없음"이라고 명시하세요.
4. 답변은 한국어로 작성하고, 핵심 인사이트를 불릿 포인트로 정리해 주세요.
"""


# ─────────────────────────────────────────────────────
# 공개 인터페이스
# ─────────────────────────────────────────────────────

class RAGResult:
    """RAG 답변 결과 컨테이너"""
    def __init__(
        self,
        ticker: str,
        query: str,
        answer: str,
        facts_used: int,
        top_fact_score: float,
    ):
        self.ticker = ticker
        self.query = query
        self.answer = answer
        self.facts_used = facts_used
        self.top_fact_score = top_fact_score


def ask(ticker: str, query: str, top_k: int = 20) -> RAGResult:
    """
    KG-RAG 질의 실행.

    Args:
        ticker: 기업 node_id (예: "NASDAQ:AAPL", "KRX:005930")
        query: 사용자 질문
        top_k: 프롬프트에 포함할 최대 팩트 수

    Returns:
        RAGResult 객체
    """
    logger.info(f"🔍 RAG 질의 시작 | ticker={ticker} | query='{query}'")

    # 1. ACTIVE 팩트 조회
    raw_facts = GraphClient.get_active_facts(subject_id=ticker)
    logger.info(f"  ACTIVE 팩트 {len(raw_facts)}개 조회됨")

    if not raw_facts:
        answer = f"현재 '{ticker}'에 대한 저장된 팩트가 없습니다. 파이프라인을 먼저 실행하여 데이터를 수집해 주세요."
        return RAGResult(ticker=ticker, query=query, answer=answer, facts_used=0, top_fact_score=0.0)

    # 2. Decay 점수 적용 후 컨텍스트 블록 생성
    enriched = enrich_facts_with_decay(raw_facts)
    top_facts = enriched[:top_k]
    context_block = _build_context_block(raw_facts, top_k=top_k)
    top_score = top_facts[0].get("decay_score", 0.0) if top_facts else 0.0

    # 3. 프롬프트 구성 및 Gemini 호출
    system_prompt = _build_system_prompt(ticker, context_block)
    full_prompt = f"{system_prompt}\n\n[사용자 질문]: {query}"

    logger.info(f"  프롬프트 구성 완료 (팩트 {len(top_facts)}개 포함), Gemini 호출 중...")

    try:
        response = _model.generate_content(full_prompt)
        answer = response.text
        logger.success(f"  ✅ Gemini 응답 수신 완료 ({len(answer)}자)")
    except Exception as e:
        logger.error(f"  Gemini 호출 실패: {e}")
        answer = f"LLM 호출 중 오류가 발생했습니다: {e}"

    return RAGResult(
        ticker=ticker,
        query=query,
        answer=answer,
        facts_used=len(top_facts),
        top_fact_score=top_score,
    )
