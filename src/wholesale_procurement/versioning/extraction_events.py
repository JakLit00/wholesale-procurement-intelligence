from datetime import UTC, datetime

import pandas as pd

from wholesale_procurement.versioning.identity import (
    build_metadata_revision_id,
    build_publication_version_id,
    hash_identity,
)

EXTRACTION_EVENT_COLUMNS = [
    "market_code",
    "publication_id",
    "publication_date",
    "publication_time",
    "source_url",
    "extracted_at",
    "content_hash",
    "source_snapshot",
    "record_count",
]


def build_extraction_events(
    inventory: pd.DataFrame,
) -> pd.DataFrame:
    missing_columns = (
        set(EXTRACTION_EVENT_COLUMNS)
        - set(inventory.columns)
    )

    if missing_columns:
        raise ValueError(
            f"Missing extraction event columns: "
            f"{sorted(missing_columns)}"
        )

    events = inventory[EXTRACTION_EVENT_COLUMNS].copy()

    event_ids: list[str] = []
    version_ids: list[str] = []
    revision_ids: list[str] = []

    for (
        market_code,
        publication_id,
        publication_date,
        publication_time,
        source_url,
        extracted_at,
        content_hash,
        source_snapshot,
        record_count,
    ) in events.itertuples(index=False, name=None):
        if (
            pd.isna(extracted_at)
            or not isinstance(extracted_at, datetime)
            or extracted_at.utcoffset() is None
        ):
            raise ValueError("Invalid extraction event timestamp.")

        if (
            not isinstance(source_snapshot, str)
            or not source_snapshot.strip()
        ):
            raise ValueError("Invalid extraction event snapshot.")

        if (
            not isinstance(record_count, int)
            or isinstance(record_count, bool)
            or record_count <= 0
        ):
            raise ValueError("Invalid extraction event record count.")

        if pd.isna(publication_time):
            publication_time = None

        version_id = build_publication_version_id(
            market_code=market_code,
            publication_id=publication_id,
            content_hash=content_hash,
        )

        revision_id = build_metadata_revision_id(
            market_code=market_code,
            publication_id=publication_id,
            publication_date=publication_date,
            publication_time=publication_time,
            source_url=source_url,
        )

        # A market can have only one snapshot per extraction timestamp.
        # Excluding file paths keeps IDs stable across runtime environments.
        event_id = hash_identity(
            [
                "extraction_event",
                market_code,
                extracted_at.astimezone(UTC).isoformat(),
            ]
        )

        event_ids.append(event_id)
        version_ids.append(version_id)
        revision_ids.append(revision_id)

    events["extraction_event_id"] = pd.Series(
        event_ids,
        index=events.index,
        dtype="string",
    )

    events["publication_version_id"] = pd.Series(
        version_ids,
        index=events.index,
        dtype="string",
    )

    events["metadata_revision_id"] = pd.Series(
        revision_ids,
        index=events.index,
        dtype="string",
    )

    events["extracted_at"] = pd.to_datetime(
        events["extracted_at"],
        utc=True,
    )

    if not events["extraction_event_id"].is_unique:
        raise ValueError("Duplicate extraction event identity.")

    if not events["source_snapshot"].is_unique:
        raise ValueError("Duplicate extraction event snapshot.")

    return events.sort_values(
        ["extracted_at", "extraction_event_id"]
    ).reset_index(drop=True)