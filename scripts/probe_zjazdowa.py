import logging

from wholesale_procurement.extraction.http_capture import capture_http_market


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    _, records = capture_http_market("zjazdowa")

    print("\nRecords by category:")
    print(records["category_raw"].value_counts())


if __name__ == "__main__":
    main()