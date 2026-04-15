"""
ingestion/rss_collector.py — RSS 뉴스 수집기
한국경제, 매일경제, 네이버 금융 등에서 RSS 피드를 수집합니다.
"""
import hashlib
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Optional

import feedparser
import httpx
from loguru import logger

from schema.models import RawNewsItem


# ──────────────────────────────────────────────
# 수집 대상 RSS 피드 목록
# ──────────────────────────────────────────────

RSS_FEEDS = {
    "한국경제": [
        "https://www.hankyung.com/feed/economy",
        "https://www.hankyung.com/feed/finance",
        "https://www.hankyung.com/feed/stock",
    ],
    "매일경제": [
        "https://www.mk.co.kr/rss/30000001/",   # 증권
        "https://www.mk.co.kr/rss/30200030/",   # 기업·경영
    ],
    "연합뉴스 경제": [
        "https://www.yna.co.kr/rss/economy.xml",
        "https://www.yna.co.kr/rss/stock.xml",
    ],
    "조선비즈": [
        "https://biz.chosun.com/site/data/rss_feed/stock.xml",
        "https://biz.chosun.com/site/data/rss_feed/economy.xml",
    ],
}


def _parse_pub_date(entry) -> Optional[datetime]:
    """RSS Entry의 발행일을 파싱합니다."""
    for attr in ("published", "updated"):
        raw = getattr(entry, attr, None)
        if raw:
            try:
                return parsedate_to_datetime(raw).astimezone(timezone.utc)
            except Exception:
                pass
    return datetime.now(timezone.utc)


def _clean_text(text: str) -> str:
    """HTML 태그 등 불필요한 텍스트 제거"""
    import re
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def fetch_rss_source(source_name: str, feed_url: str) -> list[RawNewsItem]:
    """단일 RSS 피드 URL에서 뉴스 아이템 수집"""
    items: list[RawNewsItem] = []
    try:
        feed = feedparser.parse(feed_url)
        if feed.bozo and not feed.entries:
            logger.warning(f"RSS 파싱 오류 [{source_name}]: {feed_url}")
            return items

        for entry in feed.entries:
            url = getattr(entry, "link", None)
            title = getattr(entry, "title", "")
            if not url or not title:
                continue

            # 본문 추출 시도
            content = ""
            if hasattr(entry, "summary"):
                content = _clean_text(entry.summary)
            elif hasattr(entry, "content") and entry.content:
                content = _clean_text(entry.content[0].value)

            url_hash = hashlib.md5(url.encode()).hexdigest()

            items.append(RawNewsItem(
                url=url,
                title=_clean_text(title),
                content=content or None,
                source_name=source_name,
                published_at=_parse_pub_date(entry),
                url_hash=url_hash,
            ))

        logger.debug(f"  📰 {source_name}: {len(items)}개 수집 ({feed_url})")
    except Exception as e:
        logger.error(f"RSS 수집 실패 [{source_name}] {feed_url}: {e}")
    return items


def collect_all_rss() -> list[RawNewsItem]:
    """모든 RSS 소스에서 뉴스 수집"""
    all_items: list[RawNewsItem] = []
    seen_hashes: set[str] = set()

    for source_name, urls in RSS_FEEDS.items():
        for url in urls:
            items = fetch_rss_source(source_name, url)
            for item in items:
                if item.url_hash not in seen_hashes:
                    seen_hashes.add(item.url_hash)
                    all_items.append(item)

    logger.info(f"📰 RSS 전체 수집 완료: {len(all_items)}개 (중복 제거 후)")
    return all_items
