import time
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, StaleElementReferenceException
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class NoticeScraperConfig:
    """Configuration for the notice scraper."""
    BASE_URL = "https://pipeline2.kindermorgan.com/Notices/Notices.aspx?type={notice_type}&code=NGPL"
    NOTICE_LINK_XPATH = "//td//a[contains(@id, 'lnkbtnDownload')]"
    WAIT_TIMEOUT = 15
    IMPLICIT_WAIT = 5


class NoticeScraper:
    """Scrapes notices from Kinder Morgan's electronic bulletin board."""

    def __init__(self, output_dir: str = "notices", notice_type: str = "Critical"):
        self.config = NoticeScraperConfig()
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        self.notice_type = notice_type
        self.metadata: List[Dict] = []
        self.driver: Optional[webdriver.Chrome] = None

    def _init_driver(self):
        """Initialize Chrome WebDriver."""
        if self.driver is None:
            options = webdriver.ChromeOptions()
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            try:
                service = Service(ChromeDriverManager().install())
                self.driver = webdriver.Chrome(service=service, options=options)
            except Exception as e:
                logger.warning(f"Failed to use webdriver-manager: {e}, trying direct path")
                self.driver = webdriver.Chrome(options=options)
            self.driver.implicitly_wait(self.config.IMPLICIT_WAIT)

    def _quit_driver(self):
        """Close the WebDriver."""
        if self.driver:
            self.driver.quit()
            self.driver = None

    def _wait_for_element(self, locator: tuple, timeout: int = None) -> None:
        """Wait for an element to be present."""
        if timeout is None:
            timeout = self.config.WAIT_TIMEOUT
        try:
            WebDriverWait(self.driver, timeout).until(
                EC.presence_of_element_located(locator)
            )
        except TimeoutException:
            logger.warning(f"Element not found: {locator}")

    def _wait_for_element_clickable(self, locator: tuple, timeout: int = None):
        """Wait for an element to be clickable and return it."""
        if timeout is None:
            timeout = self.config.WAIT_TIMEOUT
        return WebDriverWait(self.driver, timeout).until(
            EC.element_to_be_clickable(locator)
        )

    def _navigate_to_landing_page(self):
        """Navigate to the notices page for the specified notice type."""
        type_param = {
            "Critical": "C",
            "Non-Critical": "N",
            "Planned Service Outage": "P"
        }.get(self.notice_type, "C")

        url = self.config.BASE_URL.format(notice_type=type_param)
        logger.info(f"Navigating to {self.notice_type} notices: {url}")
        self.driver.get(url)
        time.sleep(2)

    def _wait_for_notices_table(self):
        """Wait for the notices table to load."""
        try:
            self._wait_for_element((By.XPATH, self.config.NOTICE_LINK_XPATH), timeout=15)
            logger.info("Notices table loaded successfully")
        except TimeoutException as e:
            logger.error(f"Failed to load notices table: {e}")
            raise

    def _get_notice_subjects(self) -> List[Dict]:
        """Extract all notice subjects from the table."""
        notices = []
        try:
            self._wait_for_element((By.XPATH, self.config.NOTICE_LINK_XPATH), timeout=15)
            notice_links = self.driver.find_elements(By.XPATH, self.config.NOTICE_LINK_XPATH)

            logger.info(f"Found {len(notice_links)} notices on page")
            for idx, link in enumerate(notice_links):
                try:
                    subject_text = link.text.strip()
                    if subject_text:
                        notices.append({
                            "index": idx,
                            "subject": subject_text,
                            "link_element": link
                        })
                        logger.debug(f"Notice {idx}: {subject_text}")
                except Exception as e:
                    logger.debug(f"Error extracting notice {idx}: {e}")

        except TimeoutException:
            logger.error("Could not find notice links")

        return notices

    def _click_notice_link(self, link_element):
        """Click on a notice link to open its detail page."""
        try:
            self.driver.execute_script("arguments[0].scrollIntoView(true);", link_element)
            time.sleep(0.5)
            try:
                link_element.click()
            except Exception as click_error:
                logger.debug(f"Standard click failed ({click_error}), trying JavaScript click")
                self.driver.execute_script("arguments[0].click();", link_element)
            time.sleep(3)
            logger.info("Clicked on notice link")
        except Exception as e:
            logger.error(f"Failed to click notice link: {e}")
            raise

    def _save_notice_html(self, subject: str, notice_index: int) -> str:
        """Save the current page's HTML to a file."""
        try:
            html_content = self.driver.page_source
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            safe_subject = "".join(c for c in subject if c.isalnum() or c in (' ', '-', '_'))[:50]
            filename = f"notice_{notice_index}_{timestamp}_{safe_subject}.html"
            filepath = self.output_dir / filename

            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(html_content)

            logger.info(f"Saved notice HTML to {filepath}")
            return str(filepath)
        except Exception as e:
            logger.error(f"Failed to save notice HTML: {e}")
            raise

    def _save_metadata(self, subject: str, notice_index: int, html_path: str):
        """Save metadata about the downloaded notice."""
        metadata_entry = {
            "index": notice_index,
            "subject": subject,
            "html_file": html_path,
            "download_date": datetime.now().isoformat(),
            "source_url": self.config.BASE_URL
        }
        self.metadata.append(metadata_entry)
        logger.info(f"Metadata saved for notice {notice_index}")

    def _save_metadata_file(self):
        """Save all metadata to a JSON file."""
        metadata_path = self.output_dir / "metadata.json"
        with open(metadata_path, 'w', encoding='utf-8') as f:
            json.dump(self.metadata, f, indent=2)
        logger.info(f"Metadata file saved to {metadata_path}")

    def fetch_notices(self, max_notices: Optional[int] = None):
        """Fetch and download notices of the specified type."""
        try:
            self._init_driver()
            self._navigate_to_landing_page()
            self._wait_for_notices_table()

            notices = self._get_notice_subjects()

            if max_notices:
                notices = notices[:max_notices]

            for i, notice in enumerate(notices):
                try:
                    logger.info(f"Processing notice {i+1}/{len(notices)}: {notice['subject']}")

                    notice_links = self.driver.find_elements(By.XPATH, self.config.NOTICE_LINK_XPATH)
                    if i < len(notice_links):
                        self._click_notice_link(notice_links[i])
                        html_path = self._save_notice_html(notice['subject'], i)
                        self._save_metadata(notice['subject'], i, html_path)

                        self.driver.back()
                        time.sleep(2)
                    else:
                        logger.warning(f"Notice index {i} out of range")

                except Exception as e:
                    logger.error(f"Failed to process notice {i}: {e}")
                    try:
                        self.driver.back()
                        time.sleep(2)
                    except:
                        pass
                    continue

            self._save_metadata_file()
            logger.info(f"Successfully downloaded {len(self.metadata)} notices")

        finally:
            self._quit_driver()

    def fetch_single_notice(self, subject_index: int) -> Optional[str]:
        """Fetch a single notice by its index in the table."""
        try:
            self._init_driver()
            self._navigate_to_landing_page()
            self._wait_for_notices_table()

            notices = self._get_notice_subjects()

            if subject_index >= len(notices):
                logger.error(f"Notice index {subject_index} out of range")
                return None

            notice = notices[subject_index]
            logger.info(f"Processing notice {subject_index}: {notice['subject']}")

            notice_links = self.driver.find_elements(By.XPATH, self.config.NOTICE_LINK_XPATH)
            if subject_index >= len(notice_links):
                logger.error(f"Notice index {subject_index} out of range for current links")
                return None

            self._click_notice_link(notice_links[subject_index])
            html_path = self._save_notice_html(notice['subject'], subject_index)
            self._save_metadata(notice['subject'], subject_index, html_path)
            self._save_metadata_file()

            logger.info(f"Successfully downloaded notice {subject_index}")
            return html_path

        except Exception as e:
            logger.error(f"Failed to fetch notice: {e}")
            return None
        finally:
            self._quit_driver()


if __name__ == "__main__":
    scraper = NoticeScraper(output_dir="notices")
    scraper.fetch_notices(max_notices=3)
