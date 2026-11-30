from datetime import UTC, datetime
from pathlib import Path

from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

SOURCE_URL = "https://www.targpiast.com.pl/pl/notowania-cenowe"
SELECT_ID = "priceListDropDownList"
TABLE_SELECTOR = "div.table-responsive table"
WAIT_TIMEOUT = 20


def main() -> None:
    options = webdriver.ChromeOptions()
    options.add_argument("--window-size=1280,900")

    with webdriver.Chrome(options=options) as driver:
        driver.set_page_load_timeout(30)
        driver.get(SOURCE_URL)

        wait = WebDriverWait(driver, WAIT_TIMEOUT)

        dropdown = wait.until(
            EC.element_to_be_clickable((By.ID, SELECT_ID))
        )

        price_list = Select(dropdown)

        current_option = price_list.first_selected_option
        current_id = current_option.get_attribute("value")

        print(f"Current URL: {driver.current_url}")
        print(f"Current publication ID: {current_id}")
        print(f"Current publication date: {current_option.text}")
        print(f"Dropdown onchange: {dropdown.get_dom_attribute('onchange')}")

        old_table = wait.until(
            EC.visibility_of_element_located(
                (By.CSS_SELECTOR, TABLE_SELECTOR)
            )
        )

        old_table_text = old_table.text
        old_url = driver.current_url

        archive_options = price_list.options

        if len(archive_options) < 2:
            raise ValueError("No historical publications found.")

        target_option = archive_options[1]
        target_id = target_option.get_attribute("value")
        target_date = target_option.text

        if not target_id:
            raise ValueError("Missing historical publication ID.")

        print("\nTarget publication:")
        print(f"ID: {target_id}")
        print(f"Date: {target_date}")

        price_list.select_by_value(target_id)

        try:
            wait.until(EC.staleness_of(old_table))
            print("\nPrevious table was replaced.")

        except TimeoutException:
            print("\nPrevious table was not replaced.")

        wait.until(
            lambda browser: browser.execute_script(
                "return document.readyState"
            ) == "complete"
        )

        dropdown = wait.until(
            EC.presence_of_element_located((By.ID, SELECT_ID))
        )

        selected_option = Select(dropdown).first_selected_option
        selected_id = selected_option.get_attribute("value")

        new_table = wait.until(
            EC.visibility_of_element_located(
                (By.CSS_SELECTOR, TABLE_SELECTOR)
            )
        )

        print("\nPublication after selection:")
        print(f"Selected ID: {selected_id}")
        print(f"Selected date: {selected_option.text}")
        print(f"Current URL: {driver.current_url}")
        print(f"URL changed: {old_url != driver.current_url}")
        print(f"Table content changed: {old_table_text != new_table.text}")

        if selected_id != target_id:
            raise ValueError("Incorrect historical publication selected.")

        print("\nFirst five table rows:")

        rows = new_table.find_elements(By.TAG_NAME, "tr")

        for row in rows[:5]:
            print(row.text)

        if old_table_text == new_table.text:
            print("\nTable update could not be confirmed. Snapshot not saved.")
            return

        html = driver.page_source.encode("utf-8")
        extracted_at = datetime.now(UTC)
        timestamp = extracted_at.strftime("%Y%m%dT%H%M%S%fZ")

        output_path = Path("data/diagnostics/targpiast") / f"{timestamp}.html"
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with output_path.open("xb") as file:
            file.write(html)

        print(f"\nTotal table rows: {len(rows)}")
        print(f"Saved HTML: {output_path}")
        print(f"HTML size: {len(html)} bytes")


if __name__ == "__main__":
    main()