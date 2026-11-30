from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from wholesale_procurement.extraction import elizowka, wgro, zjazdowa
from wholesale_procurement.extraction.targpiast_browser import load_snapshot

RAW_DIRECTORY = Path("data/raw")
OUTPUT_DIRECTORY = Path("data/profiling")

HTTP_EXTRACTORS = {
    "zjazdowa": zjazdowa.build_extracted_dataframe,
    "wgro": wgro.build_extracted_dataframe,
    "elizowka": elizowka.build_extracted_dataframe,
}

COMMON_COLUMNS = [
    "market_code",
    "source_url",
    "publication_id",
    "publication_date",
    "publication_time",
    "extracted_at",
    "content_hash",
    "category_raw",
    "product_name_raw",
    "origin_raw",
    "packaging_raw",
    "price_range_raw",
    "min_price_raw",
    "max_price_raw",
    "source_snapshot",
]

REQUIRED_COLUMNS = set(COMMON_COLUMNS) - {
    "publication_time",
    "price_range_raw",
    "origin_raw",
    "category_raw",
    "source_snapshot",
}

PRODUCT_COLUMNS = [
    "market_code",
    "category_raw",
    "product_name_raw",
    "origin_raw",
    "packaging_raw",
]


def read_snapshot(
    market_code: str,
    path: Path,
) -> pd.DataFrame:
    if market_code == "targpiast":
        df = load_snapshot(path)
    else:
        extracted_at = datetime.strptime(
            path.stem,
            "%Y%m%dT%H%M%S%fZ",
        ).replace(tzinfo=UTC)

        extractor = HTTP_EXTRACTORS[market_code]

        df = extractor(
            html=path.read_bytes(),
            extracted_at=extracted_at,
        )

    if df.empty:
        raise ValueError(f"Empty snapshot: {path}")

    missing_columns = REQUIRED_COLUMNS - set(df.columns)

    if missing_columns:
        raise ValueError(
            f"Missing required columns in {path}: {missing_columns}"
        )

    if not df["market_code"].eq(market_code).all():
        raise ValueError(f"Unexpected market code in {path}")

    df["source_snapshot"] = path.as_posix()

    return df.reindex(columns=COMMON_COLUMNS)


def collect_snapshots() -> tuple[pd.DataFrame, pd.DataFrame]:
    selected_snapshots = {}
    inventory = []

    for market_code in [*HTTP_EXTRACTORS, "targpiast"]:
        directory = RAW_DIRECTORY / market_code
        files = sorted(directory.glob("*.html"))

        if not files:
            raise FileNotFoundError(
                f"No snapshots found for {market_code}."
            )

        print(f"Reading {market_code}: {len(files)} snapshots")

        for path in files:
            df = read_snapshot(market_code, path)

            publication_id = str(df["publication_id"].iloc[0])
            content_hash = str(df["content_hash"].iloc[0])
            publication_date = str(df["publication_date"].iloc[0])
            publication_time = str(df["publication_time"].iloc[0])

            version_key = (
                publication_id,
                publication_date,
                publication_time,
                content_hash,
            )

            selected_snapshots[version_key] = df

            inventory.append(
                {
                    "market_code": market_code,
                    "publication_id": publication_id,
                    "publication_date": df["publication_date"].iloc[0],
                    "publication_time": df["publication_time"].iloc[0],
                    "extracted_at": df["extracted_at"].iloc[0],
                    "content_hash": content_hash,
                    "source_snapshot": path.as_posix(),
                    "record_count": len(df),
                }
            )

    combined = pd.concat(
        list(selected_snapshots.values()),
        ignore_index=True,
    )

    inventory_df = pd.DataFrame(inventory)

    selected_paths = set(combined["source_snapshot"])

    inventory_df["included_in_export"] = (
        inventory_df["source_snapshot"].isin(selected_paths)
    )

    return combined, inventory_df


def build_product_profile(df: pd.DataFrame) -> pd.DataFrame:
    profile = (
        df.groupby(
            PRODUCT_COLUMNS,
            dropna=False,
        )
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
    OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)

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
    print(
        df.groupby("market_code")["publication_id"].nunique()
    )

    print("\nUnique product names by market:")
    print(
        df.groupby("market_code")["product_name_raw"].nunique()
    )

    print("\nExport summary:")
    print(f"Total records: {len(df)}")
    print(f"Total publications: {df['publication_id'].nunique()}")
    print(f"Product profile rows: {len(product_profile)}")
    print(f"Snapshots inspected: {len(inventory)}")
    print(f"Snapshots included: {inventory['included_in_export'].sum()}")


if __name__ == "__main__":
    main()