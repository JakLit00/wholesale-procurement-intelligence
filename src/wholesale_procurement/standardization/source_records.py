import re
from datetime import date, datetime, time

import pandas as pd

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

METADATA_COLUMNS = [
    "market_code",
    "source_url",
    "publication_id",
    "publication_date",
    "extracted_at",
    "content_hash",
]

RAW_COLUMNS = [
    "category_raw",
    "product_name_raw",
    "origin_raw",
    "packaging_raw",
    "price_range_raw",
    "min_price_raw",
    "max_price_raw",
]

REQUIRED_RAW_COLUMNS = {
    "product_name_raw",
    "packaging_raw",
    "min_price_raw",
    "max_price_raw",
}

MARKET_REQUIRED_COLUMNS = {
    "zjazdowa": {"category_raw"},
    "wgro": {"origin_raw"},
    "elizowka": {"category_raw"},
    "targpiast": {"publication_time", "price_range_raw"},
}

HASH_PATTERN = re.compile(r"[0-9a-f]{64}")


def validate_source_metadata(
    df: pd.DataFrame,
    market_code: str,
) -> None:
    for column in METADATA_COLUMNS:
        if df[column].isna().any():
            raise ValueError(f"Missing publication metadata: {column}")

        if df[column].nunique(dropna=False) != 1:
            raise ValueError(f"Inconsistent publication metadata: {column}")

    if not df["market_code"].eq(market_code).all():
        raise ValueError("Unexpected market code.")

    publication_id = df["publication_id"].iloc[0]
    source_url = df["source_url"].iloc[0]
    content_hash = df["content_hash"].iloc[0]

    if (
        not isinstance(publication_id, str)
        or not publication_id.startswith(f"{market_code}:")
        or not publication_id.split(":", 1)[1]
    ):
        raise ValueError("Invalid publication ID.")

    if not isinstance(source_url, str) or not source_url.strip():
        raise ValueError("Invalid source URL.")

    if (
        not isinstance(content_hash, str)
        or HASH_PATTERN.fullmatch(content_hash) is None
    ):
        raise ValueError("Invalid content hash.")

    publication_date = df["publication_date"].iloc[0]

    if (
        not isinstance(publication_date, date)
        or isinstance(publication_date, datetime)
    ):
        raise ValueError("Publication date must be a date.")

    extracted_at = df["extracted_at"].iloc[0]

    if (
        not isinstance(extracted_at, datetime)
        or extracted_at.utcoffset() is None
    ):
        raise ValueError("Extraction timestamp must be timezone-aware.")

    if "publication_time" not in df.columns:
        return

    if df["publication_time"].nunique(dropna=False) != 1:
        raise ValueError("Inconsistent publication time.")

    publication_time = df["publication_time"].iloc[0]

    if pd.isna(publication_time):
        if market_code == "targpiast":
            raise ValueError("Missing Targpiast publication time.")

        return

    if (
        not isinstance(publication_time, time)
        or publication_time.tzinfo is not None
    ):
        raise ValueError("Publication time must be a local time.")


def align_source_records(
    df: pd.DataFrame,
    market_code: str,
    source_snapshot: str,
) -> pd.DataFrame:
    if market_code not in MARKET_REQUIRED_COLUMNS:
        raise ValueError(f"Unsupported market: {market_code}")

    if df.empty:
        raise ValueError("Source DataFrame is empty.")

    if not df.columns.is_unique:
        raise ValueError("Duplicate source column names.")

    if not isinstance(source_snapshot, str) or not source_snapshot.strip():
        raise ValueError("Missing source snapshot path.")

    required_columns = (
        set(METADATA_COLUMNS)
        | REQUIRED_RAW_COLUMNS
        | MARKET_REQUIRED_COLUMNS[market_code]
    )

    missing_columns = required_columns - set(df.columns)

    if missing_columns:
        raise ValueError(
            f"Missing required source columns: {sorted(missing_columns)}"
        )

    unexpected_columns = set(df.columns) - set(COMMON_COLUMNS)

    if unexpected_columns:
        raise ValueError(
            f"Unexpected source columns: {sorted(unexpected_columns)}"
        )

    validate_source_metadata(df, market_code)

    result = df.copy()

    for column in RAW_COLUMNS:
        if column not in result.columns:
            result[column] = pd.Series(
                pd.NA,
                index=result.index,
                dtype="string",
            )
            continue

        # Numeric coercion would lose the original source price representation.
        values = result[column].dropna()

        if not all(isinstance(value, str) for value in values):
            raise ValueError(f"Non-string raw values in column: {column}")

        result[column] = result[column].astype("string")

    # Date-only publications must not acquire an invented midnight timestamp.
    if "publication_time" not in result.columns:
        result["publication_time"] = pd.Series(
            pd.NA,
            index=result.index,
            dtype="object",
        )

    result["publication_time"] = result["publication_time"].astype("object")

    extracted_at = pd.Timestamp(result["extracted_at"].iloc[0])

    result["extracted_at"] = extracted_at.tz_convert("UTC")
    result["source_snapshot"] = source_snapshot

    for column in (
        "market_code",
        "source_url",
        "publication_id",
        "content_hash",
        "source_snapshot",
    ):
        result[column] = result[column].astype("string")

    return result.loc[:, COMMON_COLUMNS]