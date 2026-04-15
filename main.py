"""
main.py — 메인 실행 파일
단발 실행 또는 APScheduler로 주기적 실행을 선택합니다.

사용법:
  # 단발 실행
  conda run -n stockkg python main.py --once

  # 스케줄 실행 (15분 간격)
  conda run -n stockkg python main.py --schedule
"""
import argparse
import sys

from apscheduler.schedulers.blocking import BlockingScheduler
from loguru import logger

from config import settings
from graph.graph_client import close_connection
from pipeline.runner import run_pipeline
from schema.init_schema import init_schema


def setup_logging():
    logger.remove()
    logger.add(
        sys.stderr,
        level=settings.log_level,
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}",
        colorize=True,
    )
    logger.add(
        "logs/stockkg_{time:YYYY-MM-DD}.log",
        rotation="1 day",
        retention="7 days",
        level="DEBUG",
        encoding="utf-8",
    )


def main():
    setup_logging()

    parser = argparse.ArgumentParser(description="StockKG Pipeline")
    parser.add_argument("--once", action="store_true", help="단발 실행")
    parser.add_argument("--schedule", action="store_true", help="주기적 스케줄 실행")
    parser.add_argument("--init-schema", action="store_true", help="Neo4j 스키마 초기화")
    parser.add_argument(
        "--max-news", type=int, default=50, help="1회 처리 최대 뉴스 수"
    )
    args = parser.parse_args()

    try:
        if args.init_schema:
            logger.info("Neo4j 스키마 초기화 실행...")
            init_schema()
            return

        if args.once or (not args.schedule):
            logger.info("단발 실행 모드")
            run_pipeline(max_news_per_run=args.max_news)

        elif args.schedule:
            interval = settings.ingestion_interval_minutes
            logger.info(f"스케줄 모드: {interval}분 간격으로 실행")

            scheduler = BlockingScheduler(timezone="Asia/Seoul")
            scheduler.add_job(
                func=lambda: run_pipeline(max_news_per_run=args.max_news),
                trigger="interval",
                minutes=interval,
                id="stockkg_pipeline",
                name="StockKG 파이프라인",
            )

            # 즉시 1회 실행 후 스케줄 시작
            run_pipeline(max_news_per_run=args.max_news)
            logger.info(f"⏰ 다음 실행: {interval}분 후")
            scheduler.start()

    except KeyboardInterrupt:
        logger.info("사용자 중단 (Ctrl+C)")
    finally:
        close_connection()
        logger.info("종료 완료")


if __name__ == "__main__":
    main()
