"""
schema/init_schema.py — SQLite 기반 DB 테이블 스키마 초기화
테이블과 인덱스를 생성합니다. 최초 1회 실행하면 됩니다.
"""
from loguru import logger
import sqlite3
import os
from config import settings

TABLES = [
    """
    CREATE TABLE IF NOT EXISTS Company (
        node_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        ticker TEXT,
        market TEXT,
        sector TEXT,
        industry TEXT,
        valid_from TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        valid_to TIMESTAMP,
        status TEXT DEFAULT 'ACTIVE'
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS Event (
        node_id TEXT PRIMARY KEY,
        event_type TEXT NOT NULL,
        description TEXT NOT NULL,
        event_date TIMESTAMP,
        valid_from TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        valid_to TIMESTAMP,
        status TEXT DEFAULT 'ACTIVE'
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS Fact (
        edge_id TEXT PRIMARY KEY,
        subject_id TEXT NOT NULL,
        predicate TEXT NOT NULL,
        object_value TEXT NOT NULL,
        period TEXT,
        knowledge_type TEXT,
        confidence REAL,
        source_url TEXT,
        source_name TEXT,
        published_at TIMESTAMP,
        valid_from TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        valid_to TIMESTAMP,
        status TEXT DEFAULT 'ACTIVE',
        superseded_by TEXT,
        FOREIGN KEY (subject_id) REFERENCES Company (node_id)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS News (
        url_hash TEXT PRIMARY KEY,
        url TEXT NOT NULL,
        title TEXT NOT NULL,
        content TEXT,
        summary TEXT,
        source_name TEXT NOT NULL,
        published_at TIMESTAMP,
        collected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        is_new BOOLEAN DEFAULT 1
    );
    """
]

INDEXES = [
    # 시간 기반 쿼리 최적화
    "CREATE INDEX IF NOT EXISTS idx_company_status ON Company (status);",
    "CREATE INDEX IF NOT EXISTS idx_fact_valid_from ON Fact (valid_from);",
    "CREATE INDEX IF NOT EXISTS idx_fact_status ON Fact (status);",
    "CREATE INDEX IF NOT EXISTS idx_fact_knowledge_type ON Fact (knowledge_type);",
    # bitemporal dup check
    "CREATE INDEX IF NOT EXISTS idx_fact_match ON Fact (subject_id, predicate, period, status);",
    # 뉴스 수집 시간 인덱스
    "CREATE INDEX IF NOT EXISTS idx_news_collected ON News (collected_at);"
]

def init_schema() -> None:
    """테이블과 인덱스를 로컬 SQLite DB에 생성합니다."""
    # Ensure data directory exists
    db_path = settings.sqlite_db_path
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    
    logger.info(f"🔧 SQLite 스키마 초기화 시작... ({db_path})")
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        for table_sql in TABLES:
            cursor.execute(table_sql)
            logger.info("  ✅ Table created or verified.")

        for index_sql in INDEXES:
            cursor.execute(index_sql)
            logger.info(f"  ✅ Index verified: {index_sql[:60]}...")
            
        conn.commit()
        logger.success("🎉 SQLite 스키마 초기화 완료!")
    except Exception as e:
        logger.error(f"⚠️ 스키마 초기화 중 오류 발생: {e}")
    finally:
        if 'conn' in locals():
            conn.close()

if __name__ == "__main__":
    init_schema()
