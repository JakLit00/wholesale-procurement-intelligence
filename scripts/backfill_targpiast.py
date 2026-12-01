import argparse
import logging
from datetime import date
from pathlib import Path

from wholesale_procurement.extraction.targpiast_backfill import (
    run_backfill,
)
from wholesale_procurement.extraction.webdriver_factory import (
    create_webdriver,
)

RAW_DIRECTORY = Path("data/raw/targpiast")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Download historical Targpiast publications."
    )

    parser.add_argument(
        "--start-date",
        type=date.fromisoformat,
        required=True,
    )

    parser.add_argument(
        "--end-date",
        type=date.fromisoformat,
        required=True,
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
    )

    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run Chrome without a visible browser window.",
    )

    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Download previously captured publications to detect corrections.",
    )

    args = parser.parse_args()

    if args.start_date > args.end_date:
        parser.error("Start date cannot be later than end date.")

    if args.limit is not None and args.limit <= 0:
        parser.error("Limit must be positive.")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    logging.info("Headless mode: %s", args.headless)

    with create_webdriver(headless=args.headless) as driver:
        run_backfill(
            driver=driver,
            output_directory=RAW_DIRECTORY,
            start_date=args.start_date,
            end_date=args.end_date,
            limit=args.limit,
            refresh=args.refresh,
        )


if __name__ == "__main__":
    main()