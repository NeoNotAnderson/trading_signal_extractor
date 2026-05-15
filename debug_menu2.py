"""
Debug script to understand Notices menu interaction.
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

    print("\n=== Finding Notices link ===")
    notices_link = driver.find_element(By.XPATH, "//a[text()='Notices']")
    print(f"Found: {notices_link.text}")
    print(f"Parent: {notices_link.find_element(By.XPATH, '..').tag_name}")

    print("\n=== HTML structure around Notices ===")
    parent = notices_link.find_element(By.XPATH, '..')
    print(f"Parent HTML: {parent.get_attribute('outerHTML')[:500]}")

    print("\n=== Clicking Notices link ===")
    driver.execute_script("arguments[0].click();", notices_link)
    time.sleep(2)

    print("\n=== After clicking, looking for Critical ===")
    critical_links = driver.find_elements(By.XPATH, "//*[contains(text(), 'Critical')]")
    print(f"Found {len(critical_links)} elements with 'Critical'")
    for i, elem in enumerate(critical_links[:5]):
        print(f"  {i}: tag={elem.tag_name} text='{elem.text}' visible={elem.is_displayed()}")

    print("\n=== Full HTML around Critical in dropdown ===")
    html = driver.page_source
    idx = html.find("Critical")
    if idx > 0:
        snippet = html[max(0, idx-300):idx+300]
        print(snippet)

finally:
    driver.quit()
