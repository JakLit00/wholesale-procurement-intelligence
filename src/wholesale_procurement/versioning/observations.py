from collections import Counter
from datetime import UTC, datetime

import pandas as pd

from wholesale_procurement.versioning.identity import (
    build_publication_version_id,
    hash_identity,
)

RAW_ROW_COLUMNS = [
    "category_raw",
    "product_name_raw",
    "origin_raw",
    "packaging_raw",
    "price_range_raw",
    "min_price_raw",
    "max_price_raw",
]

OBSERVATION_SOURCE_COLUMNS = [
    "market_code",
    "publication_id",
    "content_hash",
    "extracted_at",
    "source_snapshot",
    *RAW_ROW_COLUMNS,
]

OBSERVATION_IDENTITY_COLUMNS = [
    "publication_version_id",
    "raw_row_hash",
    "occurrence_ordinal",
    "observation_id",
]


def normalize_raw_value(value: object) -> str | None:
    if isinstance(value, str):
        return value

    if value is None or value is pd.NA or value is pd.NaT:
        return None

    if isinstance(value, float) and pd.isna(value):
        return None

    raise ValueError("Raw observation values must be strings or null.")


def build_raw_row_hash(values: list[object]) -> str:
    if len(values) != len(RAW_ROW_COLUMNS):
        raise ValueError("Invalid number of raw observation values.")

    # Preserve source values without applying business transformations.
    normalized = [
        normalize_raw_value(value)
        for value in values
    ]

    return hash_identity(normalized)


def assign_observation_ids(
    records: pd.DataFrame,
) -> pd.DataFrame:
    missing_columns = (
        set(OBSERVATION_SOURCE_COLUMNS)
        - set(records.columns)
    )

    if missing_columns:
        raise ValueError(
            f"Missing observation source columns: "
            f"{sorted(missing_columns)}"
        )

    existing_columns = (
        set(OBSERVATION_IDENTITY_COLUMNS)
        & set(records.columns)
    )

    if existing_columns:
        raise ValueError(
            f"Observation identity columns already exist: "
            f"{sorted(existing_columns)}"
        )

    result = records.copy()

    occurrences: Counter[
        tuple[str, datetime, str, str]
    ] = Counter()

    version_ids: list[str] = []
    row_hashes: list[str] = []
    ordinals: list[int] = []
    observation_ids: list[str] = []

    for (
        market_code,
        publication_id,
        content_hash,
        extracted_at,
        source_snapshot,
        *raw_values,
    ) in records[OBSERVATION_SOURCE_COLUMNS].itertuples(
        index=False,
        name=None,
    ):
        if (
            pd.isna(extracted_at)
            or not isinstance(extracted_at, datetime)
            or extracted_at.utcoffset() is None
        ):
            raise ValueError("Invalid observation extraction timestamp.")

        if (
            not isinstance(source_snapshot, str)
            or not source_snapshot.strip()
        ):
            raise ValueError("Invalid source snapshot.")

        version_id = build_publication_version_id(
            market_code,
            publication_id,
            content_hash,
        )

        row_hash = build_raw_row_hash(raw_values)

        # Count identical rows separately within each extraction event.
        occurrence_key = (
            version_id,
            extracted_at.astimezone(UTC),
            source_snapshot,
            row_hash,
        )

        occurrences[occurrence_key] += 1
        ordinal = occurrences[occurrence_key]

        # Extraction metadata must not change the observation identity.
        observation_id = hash_identity(
            [
                version_id,
                row_hash,
                str(ordinal),
            ]
        )

        version_ids.append(version_id)
        row_hashes.append(row_hash)
        ordinals.append(ordinal)
        observation_ids.append(observation_id)

    result["publication_version_id"] = pd.Series(
        version_ids,
        index=result.index,
        dtype="string",
    )

    result["raw_row_hash"] = pd.Series(
        row_hashes,
        index=result.index,
        dtype="string",
    )

    result["occurrence_ordinal"] = pd.Series(
        ordinals,
        index=result.index,
        dtype="int64",
    )

    result["observation_id"] = pd.Series(
        observation_ids,
        index=result.index,
        dtype="string",
    )

    return result