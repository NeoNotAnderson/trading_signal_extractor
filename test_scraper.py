"""
Integration tests for the notice scraper and parser.

Usage:
  python test_scraper.py scraper [max_notices] [notice_type]
  python test_scraper.py parser
  python test_scraper.py all [max_notices] [notice_type]

Examples:
  python test_scraper.py scraper 2 Critical
  python test_scraper.py scraper 5 "Non-Critical"
  python test_scraper.py parser
  python test_scraper.py all 3 Critical
"""
import sys
import logging
from pathlib import Path
from notice_scraper import NoticeScraper
from notice_parser import NoticeProcessor

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

TEST_OUTPUT_DIR = "test_notices"


def test_scraper(max_notices: int = 1, notice_type: str = "Critical") -> bool:
    """Test the scraper by downloading notices."""
    try:
        logger.info(f"Testing scraper ({notice_type}, max={max_notices})...")
        scraper = NoticeScraper(output_dir=TEST_OUTPUT_DIR, notice_type=notice_type)
        scraper.fetch_notices(max_notices=max_notices)
        logger.info(f"✓ Scraper test passed. Downloaded {len(scraper.metadata)} notices.")
        return True
    except Exception as e:
        logger.error(f"✗ Scraper test failed: {e}")
        return False


def test_parser() -> bool:
    """Test the parser by processing downloaded notices."""
    try:
        logger.info(f"Testing parser...")
        if not Path(TEST_OUTPUT_DIR).exists():
            logger.error(f"✗ Test directory '{TEST_OUTPUT_DIR}' not found. Run scraper test first.")
            return False

        processor = NoticeProcessor(notices_dir=TEST_OUTPUT_DIR)
        signals = processor.process_all_notices()

        logger.info(f"Processed {len(signals)} notices:")
        signal_count = sum(1 for s in signals if s['trading_signals']['is_trading_signal'])
        logger.info(f"  - {signal_count} trading signals found")

        processor.save_signals_report(signals, output_file="test_trading_signals.json")
        logger.info("✓ Parser test passed.")
        return True

    except Exception as e:
        logger.error(f"✗ Parser test failed: {e}")
        return False


def show_usage():
    """Display usage information."""
    print(__doc__)


if __name__ == "__main__":
    logger.info("=" * 60)
    logger.info("Notice Scraper & Parser Integration Tests")
    logger.info("=" * 60)

    if len(sys.argv) < 2:
        show_usage()
        sys.exit(0)

    mode = sys.argv[1]
    success = False

    if mode == "scraper":
        max_notices = int(sys.argv[2]) if len(sys.argv) > 2 else 1
        notice_type = sys.argv[3] if len(sys.argv) > 3 else "Critical"
        success = test_scraper(max_notices=max_notices, notice_type=notice_type)

    elif mode == "parser":
        success = test_parser()

    elif mode == "all":
        max_notices = int(sys.argv[2]) if len(sys.argv) > 2 else 1
        notice_type = sys.argv[3] if len(sys.argv) > 3 else "Critical"
        success = test_scraper(max_notices, notice_type) and test_parser()

    else:
        logger.error(f"Unknown command: {mode}")
        show_usage()
        sys.exit(1)

    logger.info("=" * 60)
    sys.exit(0 if success else 1)
