"""
Debug to find exact href value.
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

    print("\n=== Finding Notices link and clicking ===")
    notices_link = driver.find_element(By.XPATH, "//a[text()='Notices']")
    driver.execute_script("arguments[0].click();", notices_link)
    time.sleep(2)

    print("\n=== Finding all links in Notices submenu ===")
    all_links = driver.find_elements(By.XPATH, "//a[contains(@href, '/Notices/Notices.aspx')]")
    print(f"Found {len(all_links)} links")

    for i, link in enumerate(all_links):
        href = link.get_attribute('href')
        text = link.text
        print(f"  {i}: href='{href}' text='{text}'")

    print("\n=== Finding links that contain type=C ===")
    critical_links = driver.find_elements(By.XPATH, "//a[contains(@href, 'type=C')]")
    print(f"Found {len(critical_links)} Critical links")
    for i, link in enumerate(critical_links[:5]):
        href = link.get_attribute('href')
        text = link.text
        visible = link.is_displayed()
        print(f"  {i}: href='{href}' text='{text}' visible={visible}")

finally:
    driver.quit()
