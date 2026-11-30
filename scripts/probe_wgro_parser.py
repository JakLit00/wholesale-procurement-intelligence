from datetime import UTC, datetime
from pathlib import Path

from wholesale_procurement.extraction.wgro import (
    build_extracted_dataframe,
    calculate_content_hash,
    parse_product_rows,
)


def main() -> None:
    raw_directory = Path("data/raw/wgro")
    latest_file = max(raw_directory.glob("*.html"), default=None)

    if latest_file is None:
        raise FileNotFoundError("No WGRO HTML files found.")

    html = latest_file.read_bytes()

    extracted_at = datetime.strptime(
        latest_file.stem,
        "%Y%m%dT%H%M%S%fZ",
    ).replace(tzinfo=UTC)

    df = build_extracted_dataframe(html, extracted_at)

    print(f"Source file: {latest_file}")
    print(f"DataFrame shape: {df.shape}")
    print(f"Publication ID: {df['publication_id'].iloc[0]}")
    print(f"Content hash: {df['content_hash'].iloc[0]}")

    print("\nRecords by origin:")
    print(df["origin_raw"].value_counts(dropna=False))

    print("\nFirst ten product records:")
    print(
        df[
            [
                "product_name_raw",
                "origin_raw",
                "packaging_raw",
                "min_price_raw",
                "max_price_raw",
            ]
        ].head(10).to_string(index=False)
    )

    print("\nMissing values:")
    print(df.isna().sum())

    print("\nDistinct product names:")
    print(df["product_name_raw"].nunique())

    print("\nExact duplicate product records:")
    print(
        df.duplicated(
            subset=[
                "product_name_raw",
                "origin_raw",
                "packaging_raw",
                "min_price_raw",
                "max_price_raw",
            ]
        ).sum()
    )

    records = parse_product_rows(html)
    original_hash = calculate_content_hash(records)

    modified_records = [record.copy() for record in records]
    modified_records[0]["min_price_raw"] = "999.99"

    print("\nContent hash checks:")
    print(
        f"Reversed record order: "
        f"{original_hash == calculate_content_hash(list(reversed(records)))}"
    )
    print(
        f"Price change detected: "
        f"{original_hash != calculate_content_hash(modified_records)}"
    )


if __name__ == "__main__":
    main()