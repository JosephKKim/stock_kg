"""
api/main.py — StockKG FastAPI 서버
KG-RAG 질의응답 및 데이터 조회 엔드포인트를 제공합니다.

실행 방법:
  conda run -n stockkg uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
from pydantic import BaseModel, Field

from api.rag_engine import ask as rag_ask
from graph.graph_client import GraphClient
from graph.decay import enrich_facts_with_decay
from schema.init_schema import init_schema


# ─────────────────────────────────────────────────────
# FastAPI 앱 초기화
# ─────────────────────────────────────────────────────

app = FastAPI(
    title="StockKG API",
    description="Temporal Knowledge Graph 기반 주식 투자 정보 RAG 서버",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    """서버 시작 시 DB 스키마 확인"""
    logger.info("🚀 StockKG API 서버 시작 중...")
    init_schema()
    logger.success("✅ 서버 준비 완료")


# ─────────────────────────────────────────────────────
# 요청/응답 스키마
# ─────────────────────────────────────────────────────

class AskRequest(BaseModel):
    ticker: str = Field(..., description="기업 node_id (예: 'NASDAQ:AAPL', 'KRX:005930')")
    query: str = Field(..., description="사용자 질문 (한국어/영어 모두 가능)")
    top_k: int = Field(default=20, ge=1, le=50, description="RAG에 사용할 최대 팩트 수")


class AskResponse(BaseModel):
    ticker: str
    query: str
    answer: str
    facts_used: int
    top_fact_score: float
    generated_at: str


class FactItem(BaseModel):
    edge_id: str
    predicate: str
    object_value: str
    knowledge_type: Optional[str]
    confidence: Optional[float]
    source_name: Optional[str]
    published_at: Optional[str]
    decay_score: Optional[float]
    decay_label: Optional[str]


class StatsResponse(BaseModel):
    total_companies: int
    total_active_facts: int
    total_news: int
    generated_at: str


# ─────────────────────────────────────────────────────
# 엔드포인트
# ─────────────────────────────────────────────────────

@app.get("/health", summary="서버 상태 확인")
def health_check():
    """서버가 정상 동작 중인지 확인합니다."""
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


@app.post("/ask", response_model=AskResponse, summary="KG-RAG 질의응답")
def ask_endpoint(req: AskRequest):
    """
    Temporal KG의 최신 팩트를 기반으로 사용자 질문에 답변합니다.

    - `ticker`: 조회할 기업 ID (예: NASDAQ:AAPL, KRX:005930)
    - `query`: 투자 관련 질문
    """
    logger.info(f"POST /ask | ticker={req.ticker}, query='{req.query}'")
    result = rag_ask(ticker=req.ticker, query=req.query, top_k=req.top_k)
    return AskResponse(
        ticker=result.ticker,
        query=result.query,
        answer=result.answer,
        facts_used=result.facts_used,
        top_fact_score=result.top_fact_score,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )


@app.get(
    "/companies/{ticker}/facts",
    response_model=list[FactItem],
    summary="특정 기업의 ACTIVE 팩트 조회",
)
def get_company_facts(ticker: str):
    """
    특정 기업의 ACTIVE 상태 팩트를 Decay 점수 내림차순으로 반환합니다.

    - `ticker`: 기업 node_id (예: NASDAQ:AAPL)
    """
    raw_facts = GraphClient.get_active_facts(subject_id=ticker)
    if not raw_facts:
        raise HTTPException(
            status_code=404,
            detail=f"'{ticker}'에 대한 ACTIVE 팩트가 없습니다. 파이프라인을 먼저 실행하세요.",
        )
    enriched = enrich_facts_with_decay(raw_facts)
    return [
        FactItem(
            edge_id=f.get("edge_id", ""),
            predicate=f.get("predicate", ""),
            object_value=f.get("object_value", ""),
            knowledge_type=f.get("knowledge_type"),
            confidence=f.get("confidence"),
            source_name=f.get("source_name"),
            published_at=str(f.get("published_at")) if f.get("published_at") else None,
            decay_score=f.get("decay_score"),
            decay_label=f.get("decay_label"),
        )
        for f in enriched
    ]


@app.get("/stats", response_model=StatsResponse, summary="DB 통계 요약")
def get_stats():
    """현재 DB에 쌓인 기업 수, 팩트 수, 뉴스 수를 반환합니다."""
    import sqlite3
    import os
    from config import settings

    db_path = settings.sqlite_db_path
    if not os.path.exists(db_path):
        raise HTTPException(status_code=503, detail="DB 파일이 없습니다. 파이프라인을 먼저 실행하세요.")

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        cur.execute("SELECT COUNT(*) as cnt FROM Company WHERE status='ACTIVE'")
        companies = cur.fetchone()["cnt"]

        cur.execute("SELECT COUNT(*) as cnt FROM Fact WHERE status='ACTIVE'")
        facts = cur.fetchone()["cnt"]

        cur.execute("SELECT COUNT(*) as cnt FROM News")
        news = cur.fetchone()["cnt"]

    return StatsResponse(
        total_companies=companies,
        total_active_facts=facts,
        total_news=news,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
