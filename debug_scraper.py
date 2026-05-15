"""
Debug script to inspect the actual page structure and test clicking.
"""
import time
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service

options = webdriver.ChromeOptions()
options.add_argument("--no-sandbox")
options.add_argument("--disable-dev-shm-usage")

try:
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
except Exception:
    driver = webdriver.Chrome(options=options)

try:
    print("Opening website...")
    driver.get("https://pipeline2.kindermorgan.com/Notices/Notices.aspx?type=C&code=NGPL")
    time.sleep(3)

    print("\n=== Page title ===")
    print(driver.title)

    print("\n=== All links on page ===")
    links = driver.find_elements(By.TAG_NAME, "a")
    for i, link in enumerate(links[:20]):
        text = link.text
        href = link.get_attribute("href")
        print(f"{i}: [{text}] - {href}")

    print("\n=== Looking for 'Notices' text ===")
    elements = driver.find_elements(By.XPATH, "//*[contains(text(), 'Notices')]")
    for i, elem in enumerate(elements[:10]):
        print(f"{i}: {elem.tag_name} - {elem.text[:50]}")

    print("\n=== Looking for table rows ===")
    rows = driver.find_elements(By.XPATH, "//table//tr")
    print(f"Found {len(rows)} table rows")

    print("\n=== Looking for subject links ===")
    subject_links = driver.find_elements(By.XPATH, "//a[@class='dgvlink']")
    print(f"Found {len(subject_links)} subject links with class 'dgvlink'")
    for i, link in enumerate(subject_links[:5]):
        print(f"  {i}: {link.text}")

    print("\n=== Looking for 'CURRENT PIPELINE CONDITIONS' ===")
    pipeline_elements = driver.find_elements(By.XPATH, "//*[contains(text(), 'CURRENT PIPELINE CONDITIONS')]")
    print(f"Found {len(pipeline_elements)} elements")

    print("\n=== HTML snippet around notice data ===")
    html = driver.page_source
    idx = html.find("CURRENT PIPELINE CONDITIONS")
    if idx > 0:
        print(html[max(0, idx-500):idx+1000])

    print("\n=== Looking for all links containing 'CURRENT' or 'OUTAGE' ===")
    all_links = driver.find_elements(By.TAG_NAME, "a")
    current_links = []
    for link in all_links:
        text = link.text
        if "CURRENT" in text or "OUTAGE" in text:
            print(f"Link: {text}")
            current_links.append(link)

    if current_links:
        print(f"\n=== Trying to click first CURRENT link ===")
        link = current_links[0]
        print(f"Link text: {link.text}")
        print(f"Link visible: {link.is_displayed()}")
        print(f"Link location: {link.location}")

        # Try different clicking methods
        try:
            print("Trying direct click...")
            link.click()
            time.sleep(3)
            print("Success!")
        except Exception as e:
            print(f"Direct click failed: {e}")
            try:
                print("Trying JavaScript click...")
                driver.execute_script("arguments[0].click();", link)
                time.sleep(3)
                print("JavaScript click worked!")
            except Exception as e2:
                print(f"JavaScript click failed: {e2}")

        print(f"\nPage after click attempt:")
        print(driver.title)
        time.sleep(2)

        print("\n=== Looking for Print/Download button ===")
        buttons = driver.find_elements(By.TAG_NAME, "button")
        links = driver.find_elements(By.TAG_NAME, "a")

        print(f"Found {len(buttons)} buttons:")
        for btn in buttons[:10]:
            print(f"  Button: {btn.text}")

        print(f"\nSearching for 'print' or 'download' in links:")
        for link in links:
            text = link.text.lower()
            if "print" in text or "download" in text or "pdf" in text:
                print(f"  Link: {link.text}")

        print("\n=== Full page source snippet ===")
        html = driver.page_source
        if "print" in html.lower():
            idx = html.lower().find("print")
            print(html[max(0, idx-200):idx+200])

finally:
    driver.quit()
