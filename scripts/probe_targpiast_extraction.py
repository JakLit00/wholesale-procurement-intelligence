from pathlib import Path
from time import sleep

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select

from wholesale_procurement.extraction.targpiast import SELECT_ID
from wholesale_procurement.extraction.targpiast_browser import (
    extract_publication,
    get_selected_publication,
    open_price_page,
    read_publication_option,
)

RAW_DIRECTORY = Path("data/raw/targpiast")


def main() -> None:
    options = webdriver.ChromeOptions()
    options.add_argument("--window-size=1280,900")

    with webdriver.Chrome(options=options) as driver:
        open_price_page(driver)

        current_id, _ = get_selected_publication(driver)

        dropdown = driver.find_element(By.ID, SELECT_ID)
        archive_options = Select(dropdown).options

        if len(archive_options) < 2:
            raise ValueError("No historical publications found.")

        target_id, _ = read_publication_option(
            archive_options[1]
        )

        if target_id == current_id:
            target_id, _ = read_publication_option(
                archive_options[0]
            )

        publication_ids = [current_id, target_id]

        for index, publication_id in enumerate(publication_ids):
            if index > 0:
                sleep(3)

            print(f"\nExtracting publication: {publication_id}")

            html_path, df = extract_publication(
                driver=driver,
                output_directory=RAW_DIRECTORY,
                source_publication_id=publication_id,
            )

            print(f"Saved HTML: {html_path}")
            print(f"Saved metadata: {html_path.with_suffix('.json')}")
            print(f"DataFrame shape: {df.shape}")
            print(f"Publication ID: {df['publication_id'].iloc[0]}")
            print(f"Publication date: {df['publication_date'].iloc[0]}")
            print(f"Publication time: {df['publication_time'].iloc[0]}")
            print(f"Content hash: {df['content_hash'].iloc[0]}")

            print(f"Available prices: {df['min_price_raw'].notna().sum()}")
            print(f"Missing prices: {df['min_price_raw'].isna().sum()}")


if __name__ == "__main__":
    main()