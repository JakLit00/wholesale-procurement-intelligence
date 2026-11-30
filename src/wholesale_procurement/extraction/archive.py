from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from wholesale_procurement.extraction import elizowka, wgro, zjazdowa
from wholesale_procurement.extraction.targpiast_browser import load_snapshot
from wholesale_procurement.standardization.source_records import (
    align_source_records,
)

RAW_DIRECTORY = Path("data/raw")

HTTP_EXTRACTORS = {
    "zjazdowa": zjazdowa.build_extracted_dataframe,
    "wgro": wgro.build_extracted_dataframe,
    "elizowka": elizowka.build_extracted_dataframe,
}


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

    return align_source_records(
        df=df,
        market_code=market_code,
        source_snapshot=path.as_posix(),
    )


def collect_snapshots(
    raw_directory: Path = RAW_DIRECTORY,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    selected_snapshots = {}
    inventory = []

    for market_code in [*HTTP_EXTRACTORS, "targpiast"]:
        directory = raw_directory / market_code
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
            source_url = str(df["source_url"].iloc[0])

            # Metadata revisions are independent of product-content changes.
            version_key = (
                market_code,
                publication_id,
                publication_date,
                publication_time,
                source_url,
                content_hash,
            )

            # Retain the latest capture of each content and metadata combination.
            selected_snapshots[version_key] = df

            inventory.append(
                {
                    "market_code": market_code,
                    "publication_id": publication_id,
                    "publication_date": df["publication_date"].iloc[0],
                    "publication_time": df["publication_time"].iloc[0],
                    "source_url": source_url,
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