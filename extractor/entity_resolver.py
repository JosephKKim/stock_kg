"""
extractor/entity_resolver.py — 엔티티 해석기
추출된 Fact의 subject를 KG의 기존 Company 노드와 매핑합니다.
퍼지 매칭으로 "삼성전자", "Samsung Electronics", "삼성" 등을 동일 노드로 처리.
"""
import re
from difflib import SequenceMatcher
from typing import Optional

from loguru import logger

from graph.graph_client import GraphClient, get_session
from schema.models import AtomicFact


# ──────────────────────────────────────────────
# 알려진 기업명 별칭 매핑 (확장 가능)
# ──────────────────────────────────────────────

COMPANY_ALIASES: dict[str, str] = {
    # ── 한국 주요 기업 ──
    # 삼성전자
    "삼성전자": "KRX:005930",
    "samsung electronics": "KRX:005930",
    "samsung": "KRX:005930",
    # SK하이닉스
    "sk하이닉스": "KRX:000660",
    "sk hynix": "KRX:000660",
    "하이닉스": "KRX:000660",
    # NAVER
    "naver": "KRX:035420",
    "네이버": "KRX:035420",
    # Kakao
    "kakao": "KRX:035720",
    "카카오": "KRX:035720",
    # LG화학
    "lg화학": "KRX:051910",
    "lg chem": "KRX:051910",
    # 현대차
    "현대차": "KRX:005380",
    "현대자동차": "KRX:005380",
    "hyundai motor": "KRX:005380",
    "hyundai": "KRX:005380",

    # ── 글로벌 빅테크 (Finnhub 타겟 종목) ──
    # Apple
    "apple": "NASDAQ:AAPL",
    "애플": "NASDAQ:AAPL",
    "apple inc": "NASDAQ:AAPL",
    "aapl": "NASDAQ:AAPL",
    # NVIDIA
    "nvidia": "NASDAQ:NVDA",
    "엔비디아": "NASDAQ:NVDA",
    "nvidia corporation": "NASDAQ:NVDA",
    "nvda": "NASDAQ:NVDA",
    # TSMC
    "tsmc": "NYSE:TSM",
    "taiwan semiconductor": "NYSE:TSM",
    "taiwan semiconductor manufacturing": "NYSE:TSM",
    "tsm": "NYSE:TSM",
    # Microsoft
    "microsoft": "NASDAQ:MSFT",
    "마이크로소프트": "NASDAQ:MSFT",
    "microsoft corporation": "NASDAQ:MSFT",
    "msft": "NASDAQ:MSFT",
    # Google / Alphabet
    "google": "NASDAQ:GOOGL",
    "알파벳": "NASDAQ:GOOGL",
    "구글": "NASDAQ:GOOGL",
    "alphabet": "NASDAQ:GOOGL",
    "alphabet inc": "NASDAQ:GOOGL",
    "googl": "NASDAQ:GOOGL",
    # Meta
    "meta": "NASDAQ:META",
    "메타": "NASDAQ:META",
    "meta platforms": "NASDAQ:META",
    "facebook": "NASDAQ:META",
    "페이스북": "NASDAQ:META",
    # Amazon
    "amazon": "NASDAQ:AMZN",
    "아마존": "NASDAQ:AMZN",
    "amazon.com": "NASDAQ:AMZN",
    "amzn": "NASDAQ:AMZN",
}

# 역방향 매핑: node_id → 대표 이름
NODE_ID_TO_NAME: dict[str, str] = {
    "KRX:005930": "삼성전자",
    "KRX:000660": "SK하이닉스",
    "KRX:035420": "NAVER",
    "KRX:035720": "Kakao",
    "KRX:051910": "LG화학",
    "KRX:005380": "현대차",
    "NASDAQ:AAPL": "Apple",
    "NASDAQ:NVDA": "NVIDIA",
    "NYSE:TSM": "TSMC",
    "NASDAQ:MSFT": "Microsoft",
    "NASDAQ:GOOGL": "Alphabet/Google",
    "NASDAQ:META": "Meta",
    "NASDAQ:AMZN": "Amazon",
}

# 제거할 법인 접미사 패턴 (Inc., Corp., Ltd. 등)
_LEGAL_SUFFIX_RE = re.compile(
    r"\b(inc|corp|corporation|ltd|limited|co|plc|llc|holdings|group|technologies|technology|tech|platforms)\b\.?",
    re.IGNORECASE,
)


def normalize_entity_name(name: str) -> str:
    """엔티티 이름 정규화 (소문자, 법인 접미사 제거, 특수문자 제거)"""
    name = name.lower().strip()
    # 법인 접미사(Inc., Corp. 등) 제거
    name = _LEGAL_SUFFIX_RE.sub("", name)
    # 특수문자 및 중복 공백 표준화
    name = re.sub(r"[㈜\(\)（）\[\]\.·\-\s]+", " ", name).strip()
    return name


def resolve_entity(subject: str) -> Optional[str]:
    """
    엔티티 이름을 KG 노드 ID로 해석.

    1. 정확한 별칭 매핑 시도
    2. 부분 문자열 매핑
    3. 퍼지 매칭 (유사도 > 0.80)
    4. 해석 불가하면 None 반환

    Args:
        subject: LLM이 추출한 엔티티 이름

    Returns:
        KG 노드 ID (예: "KRX:005930") 또는 None
    """
    normalized = normalize_entity_name(subject)

    # 1단계: 정확한 별칭 매핑
    if normalized in COMPANY_ALIASES:
        return COMPANY_ALIASES[normalized]

    # 2단계: 부분 문자열 매핑
    for alias, node_id in COMPANY_ALIASES.items():
        if alias in normalized or normalized in alias:
            logger.debug(f"부분 매핑: '{subject}' → {node_id}")
            return node_id

    # 3단계: 퍼지 유사도 매칭
    best_score = 0.0
    best_node_id = None
    for alias, node_id in COMPANY_ALIASES.items():
        score = SequenceMatcher(None, normalized, alias).ratio()
        if score > best_score:
            best_score = score
            best_node_id = node_id

    if best_score >= 0.80:
        logger.debug(f"퍼지 매칭: '{subject}' → {best_node_id} (score={best_score:.2f})")
        return best_node_id

    # 해석 불가
    logger.debug(f"엔티티 해석 실패: '{subject}' (normalized='{normalized}', best_score={best_score:.2f})")
    return None


def ensure_company_node(node_id: str) -> None:
    """노드가 DB에 존재하지 않으면 생성"""
    name = NODE_ID_TO_NAME.get(node_id, node_id)
    GraphClient.upsert_company(node_id=node_id, name=name)


def resolve_and_prepare_facts(facts: list[AtomicFact]) -> tuple[list[AtomicFact], list[AtomicFact]]:
    """
    Fact 목록을 엔티티 해석된 것과 해석 불가 두 그룹으로 분류.

    Returns:
        (resolved_facts, unresolved_facts)
    """
    resolved: list[AtomicFact] = []
    unresolved: list[AtomicFact] = []

    for fact in facts:
        node_id = resolve_entity(fact.subject)
        if node_id:
            # subject를 정규 이름으로 업데이트
            fact.subject = node_id
            resolved.append(fact)
        else:
            unresolved.append(fact)

    logger.info(
        f"엔티티 해석: {len(resolved)}개 성공 / {len(unresolved)}개 미해석"
    )
    return resolved, unresolved
