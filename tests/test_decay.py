"""
tests/test_decay.py — 감쇠 함수 단위 테스트
"""
from datetime import datetime, timezone, timedelta
import pytest

from graph.decay import compute_decay_score, get_decay_label, enrich_facts_with_decay
from schema.models import KnowledgeType


def make_dt(days_ago: float) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days_ago)


class TestDecayScore:
    def test_fresh_news_high_score(self):
        """방금 발행된 뉴스는 점수가 높아야 함"""
        score = compute_decay_score(
            KnowledgeType.SHORT_TERM_NEWS, make_dt(0.0), confidence=1.0
        )
        assert score > 0.95

    def test_old_short_term_news_low_score(self):
        """7일 지난 단기 뉴스는 점수가 낮아야 함 (반감기 2일)"""
        score = compute_decay_score(
            KnowledgeType.SHORT_TERM_NEWS, make_dt(7.0), confidence=1.0
        )
        assert score < 0.1

    def test_earnings_still_valid_after_30_days(self):
        """30일 지난 실적 정보는 아직 유효해야 함 (반감기 90일)"""
        score = compute_decay_score(
            KnowledgeType.EARNINGS, make_dt(30.0), confidence=1.0
        )
        assert score > 0.7

    def test_regulatory_barely_decays(self):
        """규제 정보는 1년이 지나도 거의 감쇠 안 함"""
        score = compute_decay_score(
            KnowledgeType.REGULATORY, make_dt(365.0), confidence=1.0
        )
        assert score > 0.95

    def test_confidence_scales_score(self):
        """낮은 confidence는 점수를 낮춤"""
        score_high = compute_decay_score(KnowledgeType.EARNINGS, make_dt(0), confidence=1.0)
        score_low = compute_decay_score(KnowledgeType.EARNINGS, make_dt(0), confidence=0.5)
        assert score_low < score_high

    def test_score_bounded_0_to_1(self):
        """점수는 항상 0~1 사이"""
        for kt in KnowledgeType:
            score = compute_decay_score(kt, make_dt(0), confidence=1.0)
            assert 0.0 <= score <= 1.0


class TestDecayLabel:
    def test_fresh_is_green(self):
        assert "🟢" in get_decay_label(0.9)

    def test_medium_is_yellow(self):
        assert "🟡" in get_decay_label(0.5)

    def test_old_is_orange(self):
        assert "🟠" in get_decay_label(0.2)

    def test_outdated_is_red(self):
        assert "🔴" in get_decay_label(0.05)
