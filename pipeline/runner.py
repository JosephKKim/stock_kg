"""
pipeline/runner.py — 전체 파이프라인 실행기
수집 → 중복 제거 → Fact 추출 → 엔티티 해석 → KG 저장
"""
import uuid
from datetime import datetime, timezone, timedelta

from loguru import logger

from extractor.entity_resolver import ensure_company_node, resolve_and_prepare_facts
from extractor.fact_extractor import batch_extract_facts
from graph.graph_client import GraphClient
from ingestion.finnhub_collector import fetch_market_news, fetch_company_news
from ingestion.rss_collector import collect_all_rss
from schema.models import AtomicFact, RawNewsItem


# Finnhub 타겟 종목 티커 목록 (화이트리스트와 연동)
TARGET_SYMBOLS = ["AAPL", "NVDA", "GOOGL", "MSFT", "META", "AMZN", "TSM"]


def _filter_new_news(items: list[RawNewsItem]) -> list[RawNewsItem]:
    """
    SQLite News 테이블을 확인해 이미 처리된 뉴스 필터링.
    새 뉴스만 반환.
    """
    new_items: list[RawNewsItem] = []
    for item in items:
        is_new = GraphClient.record_news(
            url_hash=item.url_hash,
            url=item.url,
            title=item.title,
            source_name=item.source_name,
        )
        if is_new:
            new_items.append(item)

    logger.info(
        f"중복 필터링: {len(items)}개 수집 → {len(new_items)}개 신규"
    )
    return new_items


def _save_facts_to_graph(facts: list[AtomicFact]) -> int:
    """
    해석된 AtomicFact를 Neo4j KG에 저장.
    반환값: 실제 저장된(새 팩트) 수
    """
    saved = 0
    for fact in facts:
        node_id = fact.subject  # resolve 후에는 node_id
        ensure_company_node(node_id)

        edge_id = str(uuid.uuid4())
        published_at_iso = fact.published_at.isoformat() if fact.published_at else datetime.now(timezone.utc).isoformat()

        inserted = GraphClient.upsert_fact(
            subject_id=node_id,
            predicate=fact.predicate,
            object_value=fact.object,
            edge_id=edge_id,
            knowledge_type=fact.knowledge_type.value,
            confidence=fact.confidence,
            source_url=fact.source_url,
            source_name=fact.source_name,
            published_at=published_at_iso,
            period=fact.period,
        )
        if inserted:
            saved += 1

    return saved


def run_pipeline(max_news_per_run: int = 50) -> dict:
    """
    전체 파이프라인 1회 실행.

    Args:
        max_news_per_run: 1회 실행에서 처리할 최대 뉴스 수 (API 비용 제한)

    Returns:
        실행 결과 요약 dict
    """
    start_time = datetime.now(timezone.utc)
    logger.info("=" * 60)
    logger.info(f"🚀 파이프라인 시작: {start_time.isoformat()}")
    logger.info("=" * 60)

    # ─────────────────────────────────────────
    # Step 1: 뉴스 수집
    # ─────────────────────────────────────────
    logger.info("[Step 1] 뉴스 수집 중...")

    # 1-A. 한국 경제 금융 RSS 피드
    rss_items = collect_all_rss()

    # 1-B. Finnhub 일반 시장 뉴스
    finnhub_general = fetch_market_news(category="general")

    # 1-C. Finnhub 타겟 종목별 뉴스 (화이트리스트 기업 집중 수집)
    today = datetime.now(timezone.utc).date()
    from_date = (today - timedelta(days=3)).isoformat()   # 최근 3일치
    to_date = today.isoformat()
    finnhub_targeted: list[RawNewsItem] = []
    for symbol in TARGET_SYMBOLS:
        symbol_items = fetch_company_news(symbol=symbol, from_date=from_date, to_date=to_date)
        finnhub_targeted.extend(symbol_items)
    logger.info(f"  Finnhub 타겟 수집: {TARGET_SYMBOLS} → {len(finnhub_targeted)}개")

    # 1-D. DART 공시 (API 발급 후 활성화)
    # dart_items = fetch_recent_disclosures(days_back=1)
    dart_items: list[RawNewsItem] = []

    all_raw = rss_items + finnhub_general + finnhub_targeted + dart_items
    logger.info(
        f"  수집 합계: {len(all_raw)}개 "
        f"(RSS:{len(rss_items)}, Finnhub일반:{len(finnhub_general)}, "
        f"Finnhub타겟:{len(finnhub_targeted)}, DART:{len(dart_items)})"
    )

    # ─────────────────────────────────────────
    # Step 2: 중복 제거 (SQLite 기준)
    # ─────────────────────────────────────────
    logger.info("[Step 2] 중복 제거 중...")
    new_items = _filter_new_news(all_raw)

    if not new_items:
        logger.info("새로운 뉴스가 없습니다. 파이프라인 종료.")
        return {"new_news": 0, "facts_extracted": 0, "facts_saved": 0}

    # 처리량 제한
    processing_items = new_items[:max_news_per_run]

    # ─────────────────────────────────────────
    # Step 3: LLM Fact 추출
    # ─────────────────────────────────────────
    logger.info(f"[Step 3] Fact 추출 중 ({len(processing_items)}개 뉴스)...")
    all_facts = batch_extract_facts(processing_items)

    # ─────────────────────────────────────────
    # Step 4: 엔티티 해석
    # ─────────────────────────────────────────
    logger.info("[Step 4] 엔티티 해석 중...")
    resolved_facts, unresolved_facts = resolve_and_prepare_facts(all_facts)

    if unresolved_facts:
        logger.warning(
            f"  미해석 엔티티 {len(unresolved_facts)}개 (KG 저장 보류):\n"
            + "\n".join(f"    - {f.subject}: {f.predicate}" for f in unresolved_facts[:5])
        )

    # ─────────────────────────────────────────
    # Step 5: KG 저장
    # ─────────────────────────────────────────
    logger.info(f"[Step 5] Neo4j KG 저장 중 ({len(resolved_facts)}개 팩트)...")
    saved_count = _save_facts_to_graph(resolved_facts)

    elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
    result = {
        "new_news": len(new_items),
        "processed_news": len(processing_items),
        "facts_extracted": len(all_facts),
        "facts_resolved": len(resolved_facts),
        "facts_saved": saved_count,
        "elapsed_seconds": round(elapsed, 2),
    }

    logger.success("=" * 60)
    logger.success(f"✅ 파이프라인 완료 ({elapsed:.1f}초)")
    logger.success(f"   신규 뉴스: {len(new_items)}개")
    logger.success(f"   추출 팩트: {len(all_facts)}개 → 저장: {saved_count}개")
    logger.success("=" * 60)
    return result
