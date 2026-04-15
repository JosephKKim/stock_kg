"""
graph/graph_client.py — SQLite 기반 그래프 클라이언트
Neo4j 대신 로컬 SQLite DB를 사용하여 (Node, Edge) Bitemporal 형태로 저장합니다.
"""
from __future__ import annotations

import sqlite3
import os
from contextlib import contextmanager
from typing import Generator
from datetime import datetime, timezone

from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential

from config import settings

_conn: sqlite3.Connection | None = None

def get_connection() -> sqlite3.Connection:
    """싱글톤 SQLite 커넥션 반환"""
    global _conn
    if _conn is None:
        db_path = settings.sqlite_db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        # SQLite는 기본적으로 connection isolation이 작동하므로 isolation_level(autocommit) 제어를 할 수 있습니다.
        # 여기서는 트랜잭션을 수동 제어하기 위해 기본값을 둡니다.
        _conn = sqlite3.connect(db_path, check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        logger.success(f"✅ SQLite 연결 성공! ({db_path})")
    return _conn

def close_connection() -> None:
    """커넥션 종료"""
    global _conn
    if _conn:
        _conn.close()
        _conn = None
        logger.info("SQLite 연결 종료")

@contextmanager
def get_session() -> Generator[sqlite3.Cursor, None, None]:
    """커서 컨텍스트 매니저 (기본 트랜잭션 관리 유지)"""
    conn = get_connection()
    cursor = conn.cursor()
    try:
        yield cursor
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        cursor.close()

class GraphClient:
    """SQLite 기반 테이블 그래프 작업 클라이언트"""

    # ──────────────────────────────────────────────
    # 기업 노드 관리
    # ──────────────────────────────────────────────

    @staticmethod
    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
    def upsert_company(node_id: str, name: str, **props) -> None:
        """기업 노드 생성 또는 업데이트 (UPSERT)"""
        with get_session() as cursor:
            # SQLite >= 3.24 (UPSERT - INSERT ... ON CONFLICT)
            ticker = props.get("ticker")
            market = props.get("market")
            sector = props.get("sector")
            industry = props.get("industry")
            
            cursor.execute(
                """
                INSERT INTO Company (node_id, name, ticker, market, sector, industry, status, valid_from)
                VALUES (?, ?, ?, ?, ?, ?, 'ACTIVE', CURRENT_TIMESTAMP)
                ON CONFLICT(node_id) DO UPDATE SET
                    name=excluded.name,
                    ticker=excluded.ticker,
                    market=excluded.market,
                    sector=excluded.sector,
                    industry=excluded.industry;
                """,
                (node_id, name, ticker, market, sector, industry)
            )

    # ──────────────────────────────────────────────
    # 팩트 엣지 관리 (Bitemporal)
    # ──────────────────────────────────────────────

    @staticmethod
    def upsert_fact(
        subject_id: str,
        predicate: str,
        object_value: str,
        edge_id: str,
        knowledge_type: str,
        confidence: float,
        source_url: str,
        source_name: str,
        published_at: str,
        period: str | None = None,
    ) -> bool:
        """
        팩트 엣지를 테이블에 삽입합니다.
        동일 subject + predicate의 기존 ACTIVE 팩트가 있으면 SUPERSEDES 처리.
        반환값: True=새 팩트 삽입, False=중복으로 스킵
        """
        with get_session() as cursor:
            # 중복 확인
            cursor.execute("SELECT count(*) as cnt FROM Fact WHERE edge_id = ?", (edge_id,))
            row = cursor.fetchone()
            if row and row['cnt'] > 0:
                logger.debug(f"중복 팩트 스킵: {edge_id}")
                return False

            # period가 None일 경우 IS NULL 처리
            period_condition = "period = ?" if period is not None else "period IS NULL"
            params = [edge_id, subject_id, predicate]
            if period is not None:
                params.append(period)

            # 기존 ACTIVE 팩트 SUPERSEDED 처리
            cursor.execute(f"""
                UPDATE Fact
                SET status = 'SUPERSEDED',
                    valid_to = CURRENT_TIMESTAMP,
                    superseded_by = ?
                WHERE subject_id = ?
                  AND predicate = ?
                  AND status = 'ACTIVE'
                  AND {period_condition}
            """, params)

            # 새 팩트 삽입
            cursor.execute("""
                INSERT INTO Fact (
                    edge_id, subject_id, predicate, object_value, period,
                    knowledge_type, confidence, source_url, source_name,
                    published_at, valid_from, valid_to, status
                ) VALUES (
                    ?, ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, CURRENT_TIMESTAMP, NULL, 'ACTIVE'
                )
            """, (
                edge_id, subject_id, predicate, object_value, period,
                knowledge_type, confidence, source_url, source_name,
                published_at
            ))
            logger.debug(f"✅ 팩트 삽입: {subject_id} -{predicate}-> {object_value}")
            return True

    # ──────────────────────────────────────────────
    # 뉴스 원문 기록
    # ──────────────────────────────────────────────

    @staticmethod
    def record_news(url_hash: str, url: str, title: str, source_name: str) -> bool:
        """이미 처리된 뉴스인지 확인 후 기록. True=새 뉴스"""
        with get_session() as cursor:
            cursor.execute("SELECT is_new FROM News WHERE url_hash = ?", (url_hash,))
            row = cursor.fetchone()
            
            if row:
                # 이미 존재하면 is_new 플래그 끄기 업데이트
                cursor.execute("UPDATE News SET is_new = 0 WHERE url_hash = ?", (url_hash,))
                return False
            else:
                cursor.execute("""
                    INSERT INTO News (url_hash, url, title, source_name, is_new, collected_at)
                    VALUES (?, ?, ?, ?, 1, CURRENT_TIMESTAMP)
                """, (url_hash, url, title, source_name))
                return True

    # ──────────────────────────────────────────────
    # Decay 점수 기반 조회
    # ──────────────────────────────────────────────

    @staticmethod
    def get_active_facts(subject_id: str) -> list[dict]:
        """특정 기업의 ACTIVE 팩트 전체 조회 (decay 점수용)"""
        with get_session() as cursor:
            cursor.execute("""
                SELECT *, 
                       CAST(julianday('now') - julianday(published_at) AS INTEGER) AS days_old
                FROM Fact
                WHERE subject_id = ? AND status = 'ACTIVE'
                ORDER BY published_at DESC
            """, (subject_id,))
            
            # Row 객체를 dict로 변환
            return [dict(row) for row in cursor.fetchall()]
