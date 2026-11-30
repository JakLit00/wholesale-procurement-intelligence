from dataclasses import dataclass

import pandas as pd

from wholesale_procurement.versioning.extraction_events import (
    EXTRACTION_EVENT_COLUMNS,
    build_extraction_events,
)
from wholesale_procurement.versioning.identity import (
    build_metadata_revisions,
    build_publication_versions,
)
from wholesale_procurement.versioning.observations import (
    assign_observation_ids,
)


@dataclass
class VersioningResult:
    extraction_events: pd.DataFrame
    publication_versions: pd.DataFrame
    metadata_revisions: pd.DataFrame
    observations: pd.DataFrame


def build_versioned_batch(
    records: pd.DataFrame,
    inventory: pd.DataFrame,
) -> VersioningResult:
    if records.empty or inventory.empty:
        raise ValueError("Cannot version an empty snapshot batch.")

    if "source_snapshot" not in records.columns:
        raise ValueError("Missing source snapshot column.")

    events = build_extraction_events(inventory)

    versions = build_publication_versions(events)
    revisions = build_metadata_revisions(events)

    if records["source_snapshot"].isna().any():
        raise ValueError("Missing source snapshot reference.")

    known_snapshots = set(events["source_snapshot"])
    record_snapshots = set(records["source_snapshot"])

    if not record_snapshots.issubset(known_snapshots):
        raise ValueError("Records reference unknown snapshots.")

    actual_counts = (
        records.groupby("source_snapshot")
        .size()
        .to_dict()
    )

    expected_counts = dict(
        zip(
            events["source_snapshot"],
            events["record_count"],
            strict=True,
        )
    )

    for snapshot, count in actual_counts.items():
        if count != expected_counts[snapshot]:
            raise ValueError(
                f"Snapshot record count mismatch: {snapshot}"
            )

    metadata_columns = [
        column
        for column in EXTRACTION_EVENT_COLUMNS
        if column != "record_count"
    ]

    missing_columns = set(metadata_columns) - set(records.columns)

    if missing_columns:
        raise ValueError(
            f"Missing snapshot metadata columns: {sorted(missing_columns)}"
        )

    # Reconstruct extraction identities from records to verify the inventory.
    record_inventory = records[metadata_columns].drop_duplicates().copy()

    record_inventory["record_count"] = (
        record_inventory["source_snapshot"].map(actual_counts)
    )

    record_events = build_extraction_events(record_inventory)

    for column in (
        "extraction_event_id",
        "publication_version_id",
        "metadata_revision_id",
    ):
        expected_ids = dict(
            zip(
                events["source_snapshot"],
                events[column],
                strict=True,
            )
        )

        expected = record_events["source_snapshot"].map(expected_ids)

        if not record_events[column].eq(expected).all():
            raise ValueError(
                f"Snapshot metadata mismatch: {column}"
            )

    # Select a complete representative snapshot for each content version.
    # Selecting individual rows could lose legitimate repeated observations.
    selected_events = events.drop_duplicates(
        subset=["publication_version_id"],
        keep="last",
    )

    selected_snapshots = set(
        selected_events["source_snapshot"]
    )

    if not selected_snapshots.issubset(record_snapshots):
        raise ValueError(
            "Latest snapshot records are missing."
        )

    selected_records = records.loc[
        records["source_snapshot"].isin(selected_snapshots)
    ].copy()

    expected_record_count = int(
        selected_events["record_count"].sum()
    )

    if len(selected_records) != expected_record_count:
        raise ValueError(
            "Selected observation count mismatch."
        )

    observations = assign_observation_ids(
        selected_records
    )

    expected_version_ids = dict(
        zip(
            selected_events["source_snapshot"],
            selected_events["publication_version_id"],
            strict=True,
        )
    )

    actual_version_ids = observations[
        "source_snapshot"
    ].map(expected_version_ids)

    if not observations["publication_version_id"].eq(
        actual_version_ids
    ).all():
        raise ValueError(
            "Observation publication version mismatch."
        )

    if not observations["observation_id"].is_unique:
        raise ValueError(
            "Duplicate observation identity after version selection."
        )

    observations = observations.sort_values(
        "observation_id"
    ).reset_index(drop=True)

    return VersioningResult(
        extraction_events=events,
        publication_versions=versions,
        metadata_revisions=revisions,
        observations=observations,
    )