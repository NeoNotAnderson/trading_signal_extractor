"""
Debug script to inspect Notices menu structure.
"""
import time
from selenium import webdriver
from selenium.webdriver.common.by import By

options = webdriver.ChromeOptions()
options.add_argument("--no-sandbox")
options.add_argument("--disable-dev-shm-usage")

try:
    driver = webdriver.Chrome(options=options)
except:
    driver = webdriver.Chrome()

try:
    print("Opening website...")
    driver.get("https://pipeline2.kindermorgan.com/Notices/Notices.aspx?type=C&code=NGPL")
    time.sleep(3)

    print("\n=== Looking for all 'Notices' links ===")
    all_notices_links = driver.find_elements(By.XPATH, "//a[contains(text(), 'Notices')]")
    print(f"Found {len(all_notices_links)} links with 'Notices' text")
    for i, link in enumerate(all_notices_links[:15]):
        print(f"  {i}: text='{link.text}' visible={link.is_displayed()} tag={link.tag_name}")

    print("\n=== Looking for 'Critical' links ===")
    all_critical_links = driver.find_elements(By.XPATH, "//a[contains(text(), 'Critical')]")
    print(f"Found {len(all_critical_links)} links with 'Critical' text")
    for i, link in enumerate(all_critical_links[:10]):
        print(f"  {i}: text='{link.text}' visible={link.is_displayed()}")

    print("\n=== Looking for any 'Notices' text in HTML ===")
    html = driver.page_source
    count = html.count("Notices")
    print(f"Found 'Notices' {count} times in HTML")

    print("\n=== Sample HTML around first 'Notices' in left menu ===")
    idx = html.find("<a>Notices</a>")
    if idx > 0:
        print(html[max(0, idx-200):idx+200])
    else:
        print("Pattern '<a>Notices</a>' not found, searching for 'Notices' in link")
        idx = html.lower().find('>notices<')
        if idx > 0:
            print(html[max(0, idx-200):idx+400])

finally:
    driver.quit()
