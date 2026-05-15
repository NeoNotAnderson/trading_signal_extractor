"""
Test script to validate the notice scraper and parser.
"""
import sys
import logging
from pathlib import Path
from notice_scraper import NoticeScraper
from notice_parser import NoticeParser, NoticeProcessor

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_scraper(max_notices: int = 1):
    """Test the scraper by downloading a few notices."""
    logger.info("Starting scraper test...")
    try:
        scraper = NoticeScraper(output_dir="test_notices")
        scraper.fetch_notices(max_notices=max_notices)
        logger.info(f"Test completed successfully. Downloaded {len(scraper.metadata)} notices.")
        return True
    except Exception as e:
        logger.error(f"Scraper test failed: {e}")
        return False


def test_parser():
    """Test the parser by processing downloaded notices."""
    logger.info("Starting parser test...")
    notices_dir = "test_notices"

    if not Path(notices_dir).exists():
        logger.error(f"Notices directory {notices_dir} does not exist. Run scraper test first.")
        return False

    try:
        processor = NoticeProcessor(notices_dir=notices_dir)
        signals = processor.process_all_notices()

        logger.info(f"Processed {len(signals)} notices")
        for signal in signals:
            logger.info(f"  - {signal['subject']}")
            if signal['trading_signals']['is_trading_signal']:
                logger.info(f"    Trading Signal: YES ({signal['trading_signals']['signal_type']})")

        processor.save_signals_report(signals)
        logger.info("Parser test completed successfully.")
        return True

    except Exception as e:
        logger.error(f"Parser test failed: {e}")
        return False


def test_html_validation(html_file: str) -> bool:
    """Validate that downloaded HTML file is valid."""
    logger.info(f"Validating HTML file: {html_file}")

    try:
        soup = NoticeParser.load_notice_html(html_file)
        if not soup:
            return False

        text = soup.get_text()
        required_sections = ["notice", "effective", "affected"]

        missing_sections = [s for s in required_sections if s.lower() not in text.lower()]

        if missing_sections:
            logger.warning(f"Missing expected sections: {missing_sections}")
            return False

        logger.info("HTML validation passed.")
        return True

    except Exception as e:
        logger.error(f"HTML validation failed: {e}")
        return False


if __name__ == "__main__":
    logger.info("=" * 60)
    logger.info("Running Notice Scraper & Parser Tests")
    logger.info("=" * 60)

    if len(sys.argv) > 1:
        mode = sys.argv[1]

        if mode == "scraper":
            max_notices = int(sys.argv[2]) if len(sys.argv) > 2 else 1
            success = test_scraper(max_notices=max_notices)

        elif mode == "parser":
            success = test_parser()

        elif mode == "validate":
            html_file = sys.argv[2] if len(sys.argv) > 2 else None
            if not html_file:
                logger.error("Please provide HTML file path for validation")
                success = False
            else:
                success = test_html_validation(html_file)

        elif mode == "all":
            success = test_scraper(max_notices=1) and test_parser()

        else:
            logger.error(f"Unknown mode: {mode}")
            logger.info("Usage: python test_scraper.py [scraper|parser|validate|all] [options]")
            success = False

    else:
        logger.info("Usage: python test_scraper.py [scraper|parser|validate|all] [options]")
        logger.info("  scraper [max_notices]  - Test scraper")
        logger.info("  parser                 - Test parser")
        logger.info("  validate <html_file>   - Validate HTML file")
        logger.info("  all                    - Run all tests")
        success = False

    logger.info("=" * 60)
    sys.exit(0 if success else 1)
