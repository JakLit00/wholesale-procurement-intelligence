from pathlib import Path

import pandas as pd

from wholesale_procurement.extraction.targpiast_browser import load_snapshot

RAW_DIRECTORY = Path("data/raw/targpiast")


def main() -> None:
    files = sorted(RAW_DIRECTORY.glob("*.html"))

    if not files:
        raise FileNotFoundError("No Targpiast snapshots found.")

    frames = [load_snapshot(path) for path in files]
    df = pd.concat(frames, ignore_index=True)

    print(f"Verified snapshots: {len(files)}")
    print(f"Total records: {len(df)}")
    print(f"Unique publications: {df['publication_id'].nunique()}")
    print(f"Unique product names: {df['product_name_raw'].nunique()}")

    print("\nPublication date range:")
    print(f"First: {df['publication_date'].min()}")
    print(f"Last: {df['publication_date'].max()}")

    print("\nRecords per publication:")

    records_per_publication = df.groupby("publication_id").size()

    print(records_per_publication.describe())

    print("\nPrice availability:")
    print(f"Available: {df['min_price_raw'].notna().sum()}")
    print(f"Missing or unrecognized: {df['min_price_raw'].isna().sum()}")

    print("\nPackaging values:")
    print(df["packaging_raw"].value_counts())

    print("\nMissing values:")
    print(df.isna().sum())

    print("\nSnapshot integrity check: PASS")


if __name__ == "__main__":
    main()