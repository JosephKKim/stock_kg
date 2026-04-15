"""
ingestion/finnhub_collector.py — Finnhub 뉴스 수집기
Finnhub API로 영문 금융 뉴스 헤드라인을 가져옵니다.
무료 발급: https://finnhub.io/register
"""
import hashlib
from datetime import datetime, timezone

import httpx
from loguru import logger

from config import settings
from schema.models import RawNewsItem


FINNHUB_BASE_URL = "https://finnhub.io/api/v1"

# 관심 카테고리
NEWS_CATEGORIES = ["general", "forex", "crypto", "merger"]


def _make_url_hash(url: str) -> str:
    return hashlib.md5(url.encode()).hexdigest()


def fetch_market_news(category: str = "general") -> list[RawNewsItem]:
    """Finnhub 일반 시장 뉴스 수집"""
    if not settings.finnhub_api_key:
        logger.warning("FINNHUB_API_KEY가 설정되지 않아 건너뜁니다.")
        return []

    items: list[RawNewsItem] = []
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(
                f"{FINNHUB_BASE_URL}/news",
                params={"category": category, "token": settings.finnhub_api_key},
            )
            resp.raise_for_status()
            news_list = resp.json()

        for news in news_list[:30]:  # 최대 30개
            url = news.get("url", "")
            headline = news.get("headline", "")
            if not url or not headline:
                continue

            published_at = datetime.fromtimestamp(
                news.get("datetime", 0), tz=timezone.utc
            )

            items.append(RawNewsItem(
                url=url,
                title=headline,
                content=news.get("summary", ""),
                source_name=f"Finnhub/{news.get('source', 'Unknown')}",
                published_at=published_at,
                url_hash=_make_url_hash(url),
            ))

        logger.info(f"📡 Finnhub [{category}]: {len(items)}개 수집")
    except Exception as e:
        logger.error(f"Finnhub 수집 실패 ({category}): {e}")

    return items


def fetch_company_news(symbol: str, from_date: str, to_date: str) -> list[RawNewsItem]:
    """특정 종목 관련 뉴스 수집 (예: symbol='AAPL')"""
    if not settings.finnhub_api_key:
        return []

    items: list[RawNewsItem] = []
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(
                f"{FINNHUB_BASE_URL}/company-news",
                params={
                    "symbol": symbol,
                    "from": from_date,
                    "to": to_date,
                    "token": settings.finnhub_api_key,
                },
            )
            resp.raise_for_status()
            news_list = resp.json()

        for news in news_list[:20]:
            url = news.get("url", "")
            headline = news.get("headline", "")
            if not url or not headline:
                continue

            published_at = datetime.fromtimestamp(
                news.get("datetime", 0), tz=timezone.utc
            )
            items.append(RawNewsItem(
                url=url,
                title=headline,
                content=news.get("summary", ""),
                source_name=f"Finnhub/{news.get('source', 'Unknown')}",
                published_at=published_at,
                url_hash=_make_url_hash(url),
            ))

        logger.info(f"📡 Finnhub [{symbol}]: {len(items)}개 수집")
    except Exception as e:
        logger.error(f"Finnhub 종목뉴스 수집 실패 ({symbol}): {e}")

    return items
