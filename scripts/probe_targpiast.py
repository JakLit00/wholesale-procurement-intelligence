from datetime import UTC, datetime
from pathlib import Path

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

SOURCE_URL = "https://www.targpiast.com.pl/pl/notowania-cenowe"
SELECT_ID = "priceListDropDownList"
WAIT_TIMEOUT = 20


def main() -> None:
    options = webdriver.ChromeOptions()
    options.add_argument("--window-size=1280,900")

    with webdriver.Chrome(options=options) as driver:
        driver.set_page_load_timeout(30)
        driver.get(SOURCE_URL)

        wait = WebDriverWait(driver, WAIT_TIMEOUT)

        dropdown = wait.until(
            EC.presence_of_element_located((By.ID, SELECT_ID))
        )

        price_list = Select(dropdown)

        print(f"Page title: {driver.title}")
        print(f"Current URL: {driver.current_url}")
        print(f"Browser version: {driver.capabilities['browserVersion']}")

        print("\nCurrently selected publication:")
        selected = price_list.first_selected_option

        print(f"Value: {selected.get_attribute('value')}")
        print(f"Text: {selected.text}")

        print(f"\nAvailable options: {len(price_list.options)}")

        print("\nFirst five options:")

        for option in price_list.options[:5]:
            print(
                f"Value: {option.get_attribute('value')} | "
                f"Text: {option.text}"
            )

        print("\nLast five options:")

        for option in price_list.options[-5:]:
            print(
                f"Value: {option.get_attribute('value')} | "
                f"Text: {option.text}"
            )

        html = driver.page_source.encode("utf-8")
        extracted_at = datetime.now(UTC)
        timestamp = extracted_at.strftime("%Y%m%dT%H%M%S%fZ")

        output_path = Path("data/diagnostics/targpiast") / f"{timestamp}.html"
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with output_path.open("xb") as file:
            file.write(html)

        print(f"\nSaved HTML: {output_path}")
        print(f"HTML size: {len(html)} bytes")

        soup = BeautifulSoup(html, "html.parser")
        tables = soup.find_all("table")

        print(f"\nTables found: {len(tables)}")

        for index, table in enumerate(tables, start=1):
            rows = table.find_all("tr")

            print(f"\nTable {index}")
            print(f"Attributes: {table.attrs}")
            parent = table.parent

            if parent is not None:
                print(f"Parent attributes: {parent.attrs}")
            print(f"Total rows: {len(rows)}")

            for row in rows[:3]:
                print(row)


if __name__ == "__main__":
    main()