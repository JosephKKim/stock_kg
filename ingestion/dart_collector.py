"""
ingestion/dart_collector.py — OpenDart 공시 수집기
금융감독원 DART API에서 주요 공시를 가져옵니다.
무료 API 키 발급: https://opendart.fss.or.kr
"""
import hashlib
from datetime import datetime, timezone, timedelta
from typing import Optional

import httpx
from loguru import logger

from config import settings
from schema.models import RawNewsItem


DART_BASE_URL = "https://opendart.fss.or.kr/api"

# 주요 공시 유형 코드 (A=정기공시, B=주요사항보고, C=발행공시, I=기타)
DISCLOSURE_TYPES = ["A", "B"]

# 관심 종목 코드 예시 (추후 DB 또는 설정에서 로드)
WATCH_CORP_CODES = {
    "005930": "삼성전자",
    "000660": "SK하이닉스",
    "035420": "NAVER",
    "035720": "Kakao",
    "051910": "LG화학",
    "005380": "현대차",
}


def _make_url_hash(url: str) -> str:
    return hashlib.md5(url.encode()).hexdigest()


def fetch_recent_disclosures(days_back: int = 1) -> list[RawNewsItem]:
    """
    최근 N일간의 공시 목록을 가져옵니다.

    Args:
        days_back: 며칠 전까지의 공시를 가져올지 (기본 1일)
    """
    if not settings.dart_api_key:
        logger.warning("DART_API_KEY가 설정되지 않아 공시 수집을 건너뜁니다.")
        return []

    items: list[RawNewsItem] = []
    today = datetime.now(timezone.utc)
    start_date = (today - timedelta(days=days_back)).strftime("%Y%m%d")
    end_date = today.strftime("%Y%m%d")

    try:
        with httpx.Client(timeout=30.0) as client:
            for bgn_de, end_de, pblntf_ty in [
                (start_date, end_date, "A"),
                (start_date, end_date, "B"),
            ]:
                params = {
                    "crtfc_key": settings.dart_api_key,
                    "bgn_de": bgn_de,
                    "end_de": end_de,
                    "pblntf_ty": pblntf_ty,
                    "page_no": "1",
                    "page_count": "40",
                }
                resp = client.get(f"{DART_BASE_URL}/list.json", params=params)
                resp.raise_for_status()
                data = resp.json()

                if data.get("status") != "000":
                    logger.warning(f"DART API 응답 오류: {data.get('message')}")
                    continue

                for d in data.get("list", []):
                    corp_code = d.get("corp_code", "")
                    corp_name = d.get("corp_name", "")
                    rcept_no = d.get("rcept_no", "")
                    report_nm = d.get("report_nm", "")
                    rcept_dt = d.get("rcept_dt", "")

                    # 공시 URL
                    url = f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept_no}"
                    url_hash = _make_url_hash(url)

                    # 발행 시각 파싱
                    try:
                        published_at = datetime.strptime(rcept_dt, "%Y%m%d").replace(
                            tzinfo=timezone.utc
                        )
                    except Exception:
                        published_at = today

                    items.append(RawNewsItem(
                        url=url,
                        title=f"[공시] {corp_name} — {report_nm}",
                        content=f"종목코드: {corp_code}, 접수번호: {rcept_no}",
                        source_name="OpenDart",
                        published_at=published_at,
                        url_hash=url_hash,
                    ))

        logger.info(f"📋 OpenDart 공시 수집 완료: {len(items)}개")
    except Exception as e:
        logger.error(f"OpenDart 수집 실패: {e}")

    return items
