"""
config.py — 중앙화된 설정 관리
모든 환경변수는 이 파일을 통해 접근합니다.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # === LLM ===
    gemini_api_key: str = Field(..., description="Google Gemini API Key")
    gemini_model: str = Field(
        default="gemini-2.5-flash", description="사용할 Gemini 모델"
    )

    # === Local SQLite DB ===
    sqlite_db_path: str = Field(
        default="data/stockkg.db", description="로컬 SQLite 데이터베이스 파일 경로"
    )

    # === 뉴스 소스 API ===
    dart_api_key: str = Field(default="", description="OpenDart API Key")
    finnhub_api_key: str = Field(default="", description="Finnhub API Key")

    # === 파이프라인 설정 ===
    ingestion_interval_minutes: int = Field(
        default=15, description="뉴스 수집 주기 (분)"
    )
    decay_threshold: float = Field(
        default=0.1, description="이 점수 미만이면 outdated로 표시"
    )
    log_level: str = Field(default="INFO")


# 싱글톤 인스턴스
settings = Settings()
