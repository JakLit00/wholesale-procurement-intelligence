import logging
from datetime import date
from pathlib import Path

from wholesale_procurement.extraction.targpiast_backfill import run_backfill
from wholesale_procurement.extraction.webdriver_factory import create_webdriver

logger = logging.getLogger(__name__)

RAW_DIRECTORY = Path("data/raw/targpiast")


def capture_targpiast(
    *,
    start_date: date,
    end_date: date,
    output_directory: Path = RAW_DIRECTORY,
    limit: int | None = None,
    headless: bool = True,
    refresh: bool = False,
) -> int:
    logger.info("Headless mode: %s", headless)

    with create_webdriver(headless=headless) as driver:
        downloaded_count = run_backfill(
            driver=driver,
            output_directory=output_directory,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
            refresh=refresh,
        )

    return downloaded_count