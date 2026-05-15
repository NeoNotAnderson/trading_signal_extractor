import re
import logging
from pathlib import Path
from typing import Dict, List, Optional
from bs4 import BeautifulSoup
from datetime import datetime

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class NoticeParser:
    """Parses HTML notices and extracts key trading signal information."""

    @staticmethod
    def load_notice_html(filepath: str) -> Optional[BeautifulSoup]:
        """Load and parse an HTML notice file."""
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                html_content = f.read()
            return BeautifulSoup(html_content, 'html.parser')
        except Exception as e:
            logger.error(f"Failed to load notice HTML: {e}")
            return None

    @staticmethod
    def extract_notice_details(soup: BeautifulSoup) -> Dict:
        """Extract key details from a notice."""
        details = {
            "subject": None,
            "effective_date": None,
            "affected_areas": [],
            "curtailment_info": None,
            "notice_type": None,
            "raw_text": None
        }

        try:
            text = soup.get_text()
            details["raw_text"] = text

            subject_match = re.search(r'NOTICE DETAILS.*?Subject:\s*(.+?)(?:\n|Effective)', text, re.IGNORECASE)
            if subject_match:
                details["subject"] = subject_match.group(1).strip()

            date_match = re.search(r'Effective.*?Date:\s*(.+?)(?:\n|[A-Z]{2,}:)', text, re.IGNORECASE)
            if date_match:
                details["effective_date"] = date_match.group(1).strip()

            areas_section = re.search(r'AFFECTED AREAS.*?(?=DELIVERY|$)', text, re.IGNORECASE | re.DOTALL)
            if areas_section:
                areas_text = areas_section.group(0)
                areas = re.findall(r'(?:Station|Area|Location):\s*(.+?)(?:\n|$)', areas_text, re.IGNORECASE)
                details["affected_areas"] = [area.strip() for area in areas if area.strip()]

            curtailment_match = re.search(r'(?:curtailment|reduction|volume).*?(\d+\s*%|\d+\s*mmbtu/d)', text, re.IGNORECASE)
            if curtailment_match:
                details["curtailment_info"] = curtailment_match.group(1)

            if 'force majeure' in text.lower():
                details["notice_type"] = "Force Majeure"
            elif 'maintenance' in text.lower():
                details["notice_type"] = "Maintenance"
            elif 'curtailment' in text.lower():
                details["notice_type"] = "Curtailment"
            else:
                details["notice_type"] = "Other"

        except Exception as e:
            logger.error(f"Failed to extract notice details: {e}")

        return details

    @staticmethod
    def is_trading_signal(notice_details: Dict) -> bool:
        """Determine if a notice contains a trading signal."""
        if not notice_details or not notice_details.get("raw_text"):
            return False

        text = notice_details["raw_text"].lower()
        signal_keywords = [
            "curtailment", "reduction", "force majeure",
            "outage", "shutdown", "interruption",
            "capacity", "constraint", "limitation"
        ]

        return any(keyword in text for keyword in signal_keywords)

    @staticmethod
    def extract_trading_signals(notice_details: Dict) -> Dict:
        """Extract trading signal information from notice details."""
        signals = {
            "is_trading_signal": NoticeParser.is_trading_signal(notice_details),
            "signal_type": notice_details.get("notice_type"),
            "affected_regions": notice_details.get("affected_areas"),
            "volume_impact": notice_details.get("curtailment_info"),
            "effective_date": notice_details.get("effective_date")
        }
        return signals


class NoticeProcessor:
    """Processes a batch of downloaded notices."""

    def __init__(self, notices_dir: str = "notices"):
        self.notices_dir = Path(notices_dir)

    def process_all_notices(self) -> List[Dict]:
        """Process all HTML files in the notices directory."""
        results = []

        metadata_file = self.notices_dir / "metadata.json"
        if not metadata_file.exists():
            logger.error(f"Metadata file not found at {metadata_file}")
            return results

        import json
        with open(metadata_file, 'r') as f:
            metadata = json.load(f)

        for entry in metadata:
            html_path = entry.get("html_file")
            if not html_path or not Path(html_path).exists():
                logger.warning(f"HTML file not found: {html_path}")
                continue

            soup = NoticeParser.load_notice_html(html_path)
            if not soup:
                continue

            notice_details = NoticeParser.extract_notice_details(soup)
            trading_signals = NoticeParser.extract_trading_signals(notice_details)

            result = {
                "subject": entry.get("subject"),
                "download_date": entry.get("download_date"),
                "html_file": html_path,
                "details": notice_details,
                "trading_signals": trading_signals
            }

            results.append(result)
            logger.info(f"Processed notice: {entry.get('subject')}")

        return results

    def save_signals_report(self, signals_data: List[Dict], output_file: str = "trading_signals.json"):
        """Save extracted trading signals to a JSON report."""
        filtered_signals = [s for s in signals_data if s["trading_signals"]["is_trading_signal"]]

        report_path = self.notices_dir / output_file
        import json
        with open(report_path, 'w') as f:
            json.dump(filtered_signals, f, indent=2)

        logger.info(f"Trading signals report saved to {report_path}")


if __name__ == "__main__":
    processor = NoticeProcessor(notices_dir="notices")
    signals = processor.process_all_notices()
    processor.save_signals_report(signals)
