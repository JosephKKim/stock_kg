"""
schema/models.py — Pydantic 데이터 모델 정의
KG의 노드와 엣지를 표현하는 타입-안전한 모델.
모든 팩트는 Bitemporal 속성(valid_from, valid_to, status)을 가진다.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ──────────────────────────────────────────────
# Enum 정의
# ──────────────────────────────────────────────

class NodeStatus(str, Enum):
    ACTIVE = "ACTIVE"
    SUPERSEDED = "SUPERSEDED"
    INVALIDATED = "INVALIDATED"


class EdgeStatus(str, Enum):
    ACTIVE = "ACTIVE"
    SUPERSEDED = "SUPERSEDED"
    INVALIDATED = "INVALIDATED"


class KnowledgeType(str, Enum):
    """지식 유형 → 반감기 결정에 사용"""
    REALTIME_PRICE = "REALTIME_PRICE"       # 반감기: 수 분
    SHORT_TERM_NEWS = "SHORT_TERM_NEWS"     # 반감기: 1~3일
    EARNINGS = "EARNINGS"                   # 반감기: 90일
    STRATEGY_MGMT = "STRATEGY_MGMT"        # 반감기: 180~365일
    INDUSTRY_STRUCTURE = "INDUSTRY_STRUCT"  # 반감기: 365일+
    REGULATORY = "REGULATORY"              # 명시적 갱신 필요


# ──────────────────────────────────────────────
# 원자적 팩트 (LLM 추출 결과)
# ──────────────────────────────────────────────

class AtomicFact(BaseModel):
    """LLM이 뉴스에서 추출한 개별 사실 단위"""
    subject: str = Field(..., description="주체 엔티티 (예: 삼성전자)")
    predicate: str = Field(..., description="관계/속성 (예: 영업이익)")
    object: str = Field(..., description="값/객체 (예: 10.4조원)")
    period: Optional[str] = Field(None, description="해당 기간 (예: 2025Q3)")
    knowledge_type: KnowledgeType = Field(default=KnowledgeType.SHORT_TERM_NEWS)
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    source_url: str = Field(..., description="원문 뉴스 URL")
    source_name: str = Field(..., description="출처 매체명")
    published_at: datetime = Field(..., description="뉴스 발행 시각")
    extracted_at: datetime = Field(default_factory=datetime.utcnow)


# ──────────────────────────────────────────────
# KG 노드 모델
# ──────────────────────────────────────────────

class CompanyNode(BaseModel):
    """기업 노드"""
    node_id: str = Field(..., description="고유 ID (예: KRX:005930)")
    name: str
    ticker: Optional[str] = None
    market: Optional[str] = None        # KOSPI, KOSDAQ, NYSE 등
    sector: Optional[str] = None
    industry: Optional[str] = None
    valid_from: datetime = Field(default_factory=datetime.utcnow)
    valid_to: Optional[datetime] = None
    status: NodeStatus = NodeStatus.ACTIVE


class EventNode(BaseModel):
    """이벤트 노드 (실적 발표, CEO 교체, 합병 등)"""
    node_id: str
    event_type: str                     # EARNINGS, MERGER, CEO_CHANGE 등
    description: str
    event_date: Optional[datetime] = None
    valid_from: datetime = Field(default_factory=datetime.utcnow)
    valid_to: Optional[datetime] = None
    status: NodeStatus = NodeStatus.ACTIVE


# ──────────────────────────────────────────────
# KG 엣지 (관계) 모델
# ──────────────────────────────────────────────

class FactEdge(BaseModel):
    """KG의 엣지 — AtomicFact를 그래프 관계로 표현"""
    edge_id: str                        # UUID
    subject_id: str
    predicate: str
    object_value: str
    period: Optional[str] = None
    knowledge_type: KnowledgeType = KnowledgeType.SHORT_TERM_NEWS
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    source_url: str
    source_name: str
    published_at: datetime
    valid_from: datetime = Field(default_factory=datetime.utcnow)
    valid_to: Optional[datetime] = None
    status: EdgeStatus = EdgeStatus.ACTIVE
    superseded_by: Optional[str] = None  # 이 엣지를 대체한 엣지 ID


# ──────────────────────────────────────────────
# 수집된 뉴스 원문
# ──────────────────────────────────────────────

class RawNewsItem(BaseModel):
    """수집된 뉴스 원문"""
    url: str
    title: str
    content: Optional[str] = None
    summary: Optional[str] = None
    source_name: str
    published_at: Optional[datetime] = None
    collected_at: datetime = Field(default_factory=datetime.utcnow)
    url_hash: str = ""                  # 중복 제거용

    def model_post_init(self, __context) -> None:
        if not self.url_hash:
            import hashlib
            self.url_hash = hashlib.md5(self.url.encode()).hexdigest()
