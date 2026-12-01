import argparse
import logging
from datetime import date

from wholesale_procurement.extraction.targpiast_capture import (
    capture_targpiast,
)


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

    capture_targpiast(
        start_date=args.start_date,
        end_date=args.end_date,
        limit=args.limit,
        headless=args.headless,
        refresh=args.refresh,
    )


if __name__ == "__main__":
    main()