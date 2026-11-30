from pathlib import Path

import pandas as pd

from wholesale_procurement.extraction.archive import collect_snapshots

OUTPUT_DIRECTORY = Path("data/profiling")

PRODUCT_COLUMNS = [
    "market_code",
    "category_raw",
    "product_name_raw",
    "origin_raw",
    "packaging_raw",
]


def build_product_profile(
    df: pd.DataFrame,
) -> pd.DataFrame:
    profile = (
        df.groupby(PRODUCT_COLUMNS, dropna=False)
        .agg(
            record_count=("publication_id", "size"),
            publication_count=("publication_id", "nunique"),
            first_publication=("publication_date", "min"),
            last_publication=("publication_date", "max"),
        )
        .reset_index()
    )

    return profile.sort_values(
        ["market_code", "product_name_raw", "packaging_raw"],
        na_position="last",
    )


def main() -> None:
    OUTPUT_DIRECTORY.mkdir(
        parents=True,
        exist_ok=True,
    )

    df, inventory = collect_snapshots()

    product_profile = build_product_profile(df)

    exports = {
        "source_records.csv": df,
        "product_profile.csv": product_profile,
        "snapshot_inventory.csv": inventory,
    }

    for filename, frame in exports.items():
        path = OUTPUT_DIRECTORY / filename

        frame.to_csv(
            path,
            index=False,
            encoding="utf-8-sig",
            na_rep=r"\N",
        )

        print(f"Saved: {path} | Rows: {len(frame)}")

    print("\nRecords by market:")
    print(df.groupby("market_code").size())

    print("\nPublications by market:")
    print(df.groupby("market_code")["publication_id"].nunique())

    print("\nUnique product names by market:")
    print(df.groupby("market_code")["product_name_raw"].nunique())

    print("\nExport summary:")
    print(f"Total records: {len(df)}")
    print(f"Total publications: {df['publication_id'].nunique()}")
    print(f"Product profile rows: {len(product_profile)}")
    print(f"Snapshots inspected: {len(inventory)}")
    print(f"Snapshots included: {inventory['included_in_export'].sum()}")


if __name__ == "__main__":
    main()