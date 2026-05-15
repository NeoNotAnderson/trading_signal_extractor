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
from selenium.common.exceptions import TimeoutException, NoSuchElementException, StaleElementReferenceException
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class NoticeScraperConfig:
    """Configuration for the notice scraper."""
    BASE_URL = "https://pipeline2.kindermorgan.com/Notices/Notices.aspx?type=C&code=NGPL"
    NOTICES_MENU_XPATH = "//a[contains(text(), 'Notices')]"
    CRITICAL_SUBMENU_XPATH = "//a[contains(text(), 'Critical')]"
    NOTICE_TABLE_XPATH = "//table[contains(@class, 'dgvnotices')]"
    SUBJECT_LINK_XPATH = "//a[@class='dgvlink']"
    PRINT_DOWNLOAD_BUTTON_XPATH = "//a[contains(@class, 'printdownloadbtn')] | //button[contains(text(), 'Print/Download')] | //a[contains(text(), 'Print/Download')]"
    WAIT_TIMEOUT = 10
    IMPLICIT_WAIT = 5


class NoticeScraper:
    """Scrapes notices from Kinder Morgan's electronic bulletin board."""

    def __init__(self, output_dir: str = "notices"):
        self.config = NoticeScraperConfig()
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        self.metadata: List[Dict] = []
        self.driver: Optional[webdriver.Chrome] = None

    def _init_driver(self):
        """Initialize Chrome WebDriver."""
        if self.driver is None:
            options = webdriver.ChromeOptions()
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=options)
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
        """Navigate to the landing page."""
        logger.info(f"Navigating to {self.config.BASE_URL}")
        self.driver.get(self.config.BASE_URL)
        time.sleep(2)

    def _navigate_to_critical_notices(self):
        """Navigate to Critical notices section."""
        try:
            logger.info("Clicking on Notices menu")
            notices_menu = self._wait_for_element_clickable(
                (By.XPATH, self.config.NOTICES_MENU_XPATH)
            )
            notices_menu.click()
            time.sleep(1)

            logger.info("Clicking on Critical submenu")
            critical_submenu = self._wait_for_element_clickable(
                (By.XPATH, self.config.CRITICAL_SUBMENU_XPATH)
            )
            critical_submenu.click()
            time.sleep(2)

            self._wait_for_element((By.XPATH, self.config.NOTICE_TABLE_XPATH))
            logger.info("Critical notices table loaded")
        except TimeoutException as e:
            logger.error(f"Failed to navigate to critical notices: {e}")
            raise

    def _get_notice_subjects(self) -> List[Dict]:
        """Extract all notice subjects from the table."""
        notices = []
        try:
            self._wait_for_element((By.XPATH, self.config.SUBJECT_LINK_XPATH))
            subject_elements = self.driver.find_elements(By.XPATH, self.config.SUBJECT_LINK_XPATH)

            logger.info(f"Found {len(subject_elements)} notices")
            for idx, element in enumerate(subject_elements):
                try:
                    subject_text = element.text
                    notices.append({
                        "index": idx,
                        "subject": subject_text,
                        "element": element
                    })
                    logger.debug(f"Notice {idx}: {subject_text}")
                except StaleElementReferenceException:
                    logger.warning(f"Stale element at index {idx}")

        except TimeoutException:
            logger.error("Could not find notice subject links")

        return notices

    def _click_notice_subject(self, subject_element):
        """Click on a notice subject to open its detail page."""
        try:
            self.driver.execute_script("arguments[0].scrollIntoView(true);", subject_element)
            time.sleep(0.5)
            subject_element.click()
            time.sleep(2)
            logger.info(f"Clicked on notice subject")
        except StaleElementReferenceException:
            logger.error("Subject element became stale, retrying")
            raise

    def _click_print_download_button(self):
        """Click the Print/Download button to open the printable version."""
        try:
            logger.info("Looking for Print/Download button")
            print_button = self._wait_for_element_clickable(
                (By.XPATH, self.config.PRINT_DOWNLOAD_BUTTON_XPATH)
            )
            self.driver.execute_script("arguments[0].scrollIntoView(true);", print_button)
            time.sleep(0.5)
            print_button.click()
            time.sleep(2)
            logger.info("Clicked Print/Download button")
        except TimeoutException:
            logger.error("Could not find Print/Download button")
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
        """Fetch and download all critical notices."""
        try:
            self._init_driver()
            self._navigate_to_landing_page()
            self._navigate_to_critical_notices()

            notices = self._get_notice_subjects()

            if max_notices:
                notices = notices[:max_notices]

            for notice in notices:
                try:
                    logger.info(f"Processing notice {notice['index']}: {notice['subject']}")

                    self._navigate_to_critical_notices()

                    subject_links = self.driver.find_elements(By.XPATH, self.config.SUBJECT_LINK_XPATH)
                    if notice['index'] < len(subject_links):
                        self._click_notice_subject(subject_links[notice['index']])
                        self._click_print_download_button()
                        html_path = self._save_notice_html(notice['subject'], notice['index'])
                        self._save_metadata(notice['subject'], notice['index'], html_path)

                except Exception as e:
                    logger.error(f"Failed to process notice {notice['index']}: {e}")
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
            self._navigate_to_critical_notices()

            notices = self._get_notice_subjects()

            if subject_index >= len(notices):
                logger.error(f"Notice index {subject_index} out of range")
                return None

            notice = notices[subject_index]
            logger.info(f"Processing notice {subject_index}: {notice['subject']}")

            subject_links = self.driver.find_elements(By.XPATH, self.config.SUBJECT_LINK_XPATH)
            self._click_notice_subject(subject_links[subject_index])
            self._click_print_download_button()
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
