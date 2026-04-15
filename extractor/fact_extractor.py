"""
extractor/fact_extractor.py — Gemini 기반 Atomic Fact 추출기
뉴스 기사에서 투자 관련 사실을 구조화된 형태로 추출합니다.
"""
import json
import uuid
from datetime import datetime, timezone
from typing import Optional

import google.generativeai as genai
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential

from config import settings
from extractor.prompts import (
    FACT_EXTRACTION_SYSTEM_PROMPT,
    FACT_EXTRACTION_USER_TEMPLATE,
    FEW_SHOT_EXAMPLES,
)
from schema.models import AtomicFact, KnowledgeType, RawNewsItem


# Gemini 초기화
genai.configure(api_key=settings.gemini_api_key)
_model = genai.GenerativeModel(
    model_name=settings.gemini_model,
    system_instruction=FACT_EXTRACTION_SYSTEM_PROMPT + "\n\n" + FEW_SHOT_EXAMPLES,
    generation_config=genai.GenerationConfig(
        response_mime_type="application/json",
        temperature=0.1,   # 낮은 온도 → 더 결정론적
    ),
)


def _parse_llm_response(response_text: str, news_item: RawNewsItem) -> list[AtomicFact]:
    """LLM 응답 JSON을 AtomicFact 목록으로 파싱"""
    facts: list[AtomicFact] = []
    try:
        raw_list = json.loads(response_text)
        if not isinstance(raw_list, list):
            logger.warning(f"LLM 응답이 리스트가 아님: {type(raw_list)}")
            return facts

        for item in raw_list:
            try:
                knowledge_type_str = item.get("knowledge_type", "SHORT_TERM_NEWS")
                # 유효하지 않은 타입 방어
                try:
                    knowledge_type = KnowledgeType(knowledge_type_str)
                except ValueError:
                    knowledge_type = KnowledgeType.SHORT_TERM_NEWS

                fact = AtomicFact(
                    subject=str(item.get("subject", "")).strip(),
                    predicate=str(item.get("predicate", "")).strip(),
                    object=str(item.get("object", "")).strip(),
                    period=item.get("period"),
                    knowledge_type=knowledge_type,
                    confidence=float(item.get("confidence", 0.7)),
                    source_url=news_item.url,
                    source_name=news_item.source_name,
                    published_at=news_item.published_at or datetime.now(timezone.utc),
                )

                # 빈 필드 필터링
                if fact.subject and fact.predicate and fact.object:
                    facts.append(fact)

            except Exception as e:
                logger.warning(f"팩트 파싱 오류 (스킵): {e} | raw={item}")

    except json.JSONDecodeError as e:
        logger.error(f"LLM JSON 파싱 실패: {e}\n응답: {response_text[:200]}")

    return facts


@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=30))
def extract_facts_from_news(news_item: RawNewsItem) -> list[AtomicFact]:
    """
    단일 뉴스 아이템에서 AtomicFact 목록 추출.

    Args:
        news_item: 수집된 뉴스 원문

    Returns:
        AtomicFact 목록 (없으면 빈 리스트)
    """
    content = news_item.content or news_item.summary or news_item.title
    if not content or len(content.strip()) < 20:
        logger.debug(f"내용이 너무 짧아 스킵: {news_item.title[:50]}")
        return []

    prompt = FACT_EXTRACTION_USER_TEMPLATE.format(
        source_name=news_item.source_name,
        published_at=news_item.published_at.isoformat() if news_item.published_at else "unknown",
        title=news_item.title,
        content=content[:3000],  # 토큰 제한 방지
    )

    try:
        response = _model.generate_content(prompt)
        facts = _parse_llm_response(response.text, news_item)
        logger.debug(
            f"✅ Fact 추출: '{news_item.title[:40]}...' → {len(facts)}개"
        )
        return facts
    except Exception as e:
        logger.error(f"Gemini 호출 실패: {e}")
        raise


def batch_extract_facts(
    news_items: list[RawNewsItem],
    max_items: Optional[int] = None,
) -> list[AtomicFact]:
    """
    뉴스 목록에서 일괄 Fact 추출.

    Args:
        news_items: 수집된 뉴스 목록
        max_items: 처리할 최대 개수 (None이면 전체)
    """
    if max_items:
        news_items = news_items[:max_items]

    all_facts: list[AtomicFact] = []
    failed = 0

    for i, item in enumerate(news_items):
        try:
            facts = extract_facts_from_news(item)
            all_facts.extend(facts)
        except Exception as e:
            logger.warning(f"[{i+1}/{len(news_items)}] 추출 실패 (스킵): {e}")
            failed += 1

    logger.info(
        f"📊 Fact 추출 완료: {len(all_facts)}개 추출 | "
        f"{failed}개 실패 | {len(news_items) - failed}개 성공"
    )
    return all_facts
