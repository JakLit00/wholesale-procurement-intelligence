from datetime import UTC, date, datetime, time

import pandas as pd
import pytest

from wholesale_procurement.versioning.pipeline import (
    build_versioned_batch,
)

HASH_A = "a" * 64
HASH_B = "b" * 64

SOURCE_URL = "https://example.invalid/prices"


def make_snapshot(
    snapshot: str,
    publication_id: str,
    content_hash: str,
    extraction_hour: int,
    publication_hour: int = 8,
    corrected: bool = False,
) -> tuple[list[dict[str, object]], dict[str, object]]:
    metadata: dict[str, object] = {
        "market_code": "targpiast",
        "publication_id": publication_id,
        "publication_date": date(2026, 11, 27),
        "publication_time": time(publication_hour),
        "source_url": SOURCE_URL,
        "extracted_at": datetime(
            2026, 11, 30, extraction_hour, tzinfo=UTC
        ),
        "content_hash": content_hash,
        "source_snapshot": snapshot,
    }

    first: dict[str, object] = metadata | {
        "category_raw": "Vegetables",
        "product_name_raw": "Potatoes",
        "origin_raw": None,
        "packaging_raw": "1 kg",
        "price_range_raw": "2 - 3",
        "min_price_raw": "2",
        "max_price_raw": "3",
    }

    # Identical source rows must remain distinct observations.
    second = first.copy()

    if corrected:
        second.update(
            {
                "price_range_raw": "4 - 5",
                "min_price_raw": "4",
                "max_price_raw": "5",
            }
        )

    rows = [first, second]

    inventory = metadata | {
        "record_count": len(rows),
    }

    return rows, inventory


@pytest.fixture
def snapshot_batch() -> tuple[pd.DataFrame, pd.DataFrame]:
    snapshots = [
        make_snapshot(
            "original.html",
            "targpiast:1411",
            HASH_A,
            10,
        ),
        make_snapshot(
            "repeat.html",
            "targpiast:1411",
            HASH_A,
            11,
        ),
        make_snapshot(
            "revision.html",
            "targpiast:1411",
            HASH_A,
            12,
            publication_hour=9,
        ),
        make_snapshot(
            "correction.html",
            "targpiast:1411",
            HASH_B,
            13,
            publication_hour=9,
            corrected=True,
        ),
        make_snapshot(
            "other.html",
            "targpiast:1410",
            HASH_A,
            14,
        ),
    ]

    records: list[dict[str, object]] = []
    inventory: list[dict[str, object]] = []

    for rows, snapshot_metadata in snapshots:
        inventory.append(snapshot_metadata)

        # The profiling export retains the latest identical capture.
        if snapshot_metadata["source_snapshot"] != "original.html":
            records.extend(rows)

    return pd.DataFrame(records), pd.DataFrame(inventory)


def test_versioned_batch_preserves_history(
    snapshot_batch: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    records, inventory = snapshot_batch

    result = build_versioned_batch(records, inventory)

    assert result.extraction_events.shape == (5, 12)
    assert result.publication_versions.shape == (3, 4)
    assert result.metadata_revisions.shape == (3, 6)
    assert result.observations.shape == (6, 19)

    assert result.extraction_events["extraction_event_id"].is_unique
    assert result.publication_versions["publication_version_id"].is_unique
    assert result.metadata_revisions["metadata_revision_id"].is_unique
    assert result.observations["observation_id"].is_unique

    events = result.extraction_events.set_index(
        "source_snapshot"
    )

    assert (
        events.at["original.html", "extraction_event_id"]
        != events.at["repeat.html", "extraction_event_id"]
    )

    assert (
        events.at["original.html", "publication_version_id"]
        == events.at["repeat.html", "publication_version_id"]
        == events.at["revision.html", "publication_version_id"]
    )

    assert (
        events.at["original.html", "metadata_revision_id"]
        == events.at["repeat.html", "metadata_revision_id"]
    )

    assert (
        events.at["original.html", "metadata_revision_id"]
        != events.at["revision.html", "metadata_revision_id"]
    )

    assert (
        events.at["revision.html", "metadata_revision_id"]
        == events.at["correction.html", "metadata_revision_id"]
    )

    assert (
        events.at["revision.html", "publication_version_id"]
        != events.at["correction.html", "publication_version_id"]
    )

    assert (
        events.at["original.html", "publication_version_id"]
        != events.at["other.html", "publication_version_id"]
    )

    assert set(result.observations["source_snapshot"]) == {
        "revision.html",
        "correction.html",
        "other.html",
    }

    revised_observations = result.observations.loc[
        result.observations["source_snapshot"].eq(
            "revision.html"
        )
    ]

    assert revised_observations["raw_row_hash"].nunique() == 1

    assert set(
        revised_observations["occurrence_ordinal"]
    ) == {1, 2}

    assert set(
        result.extraction_events["publication_version_id"]
    ) == set(
        result.publication_versions["publication_version_id"]
    )

    assert set(
        result.extraction_events["metadata_revision_id"]
    ) == set(
        result.metadata_revisions["metadata_revision_id"]
    )

    assert set(
        result.observations["publication_version_id"]
    ) == set(
        result.publication_versions["publication_version_id"]
    )

def test_versioned_batch_is_idempotent(
    snapshot_batch: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    records, inventory = snapshot_batch

    original_records = records.copy(deep=True)
    original_inventory = inventory.copy(deep=True)

    first = build_versioned_batch(records, inventory)

    repeated = build_versioned_batch(
        records,
        inventory,
    )

    reordered = build_versioned_batch(
        records.iloc[::-1],
        inventory.iloc[::-1],
    )

    for name in (
        "extraction_events",
        "publication_versions",
        "metadata_revisions",
        "observations",
    ):
        expected = getattr(first, name)

        pd.testing.assert_frame_equal(
            expected,
            getattr(repeated, name),
        )

        pd.testing.assert_frame_equal(
            expected,
            getattr(reordered, name),
        )

    pd.testing.assert_frame_equal(
        records,
        original_records,
    )

    pd.testing.assert_frame_equal(
        inventory,
        original_inventory,
    )


def test_new_extraction_does_not_duplicate_observations(
    snapshot_batch: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    records, inventory = snapshot_batch

    original = build_versioned_batch(
        records,
        inventory,
    )

    new_rows, new_metadata = make_snapshot(
        "new_capture.html",
        "targpiast:1411",
        HASH_A,
        15,
        publication_hour=9,
    )

    extended_records = pd.concat(
        [
            records,
            pd.DataFrame(new_rows),
        ],
        ignore_index=True,
    )

    extended_inventory = pd.concat(
        [
            inventory,
            pd.DataFrame([new_metadata]),
        ],
        ignore_index=True,
    )

    result = build_versioned_batch(
        extended_records,
        extended_inventory,
    )

    assert len(result.extraction_events) == 6

    pd.testing.assert_frame_equal(
        original.publication_versions,
        result.publication_versions,
    )

    pd.testing.assert_frame_equal(
        original.metadata_revisions,
        result.metadata_revisions,
    )

    assert len(result.observations) == 6

    assert set(result.observations["observation_id"]) == set(
        original.observations["observation_id"]
    )

    assert "new_capture.html" in set(
        result.observations["source_snapshot"]
    )

    assert "revision.html" not in set(
        result.observations["source_snapshot"]
    )


def test_reject_missing_latest_snapshot(
    snapshot_batch: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    records, inventory = snapshot_batch

    incomplete = records.loc[
        records["source_snapshot"].ne("revision.html")
    ]

    with pytest.raises(
        ValueError,
        match="Latest snapshot records are missing",
    ):
        build_versioned_batch(incomplete, inventory)


def test_reject_unknown_snapshot(
    snapshot_batch: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    records, inventory = snapshot_batch

    invalid = records.assign(
        source_snapshot="unknown.html"
    )

    with pytest.raises(
        ValueError,
        match="Records reference unknown snapshots",
    ):
        build_versioned_batch(invalid, inventory)


def test_reject_snapshot_record_count_mismatch(
    snapshot_batch: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    records, inventory = snapshot_batch

    incomplete = records.iloc[1:].copy()

    with pytest.raises(
        ValueError,
        match="Snapshot record count mismatch",
    ):
        build_versioned_batch(incomplete, inventory)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("publication_time", time(10)),
        (
            "extracted_at",
            datetime(2026, 11, 30, 20, tzinfo=UTC),
        ),
        ("content_hash", "c" * 64),
    ],
)
def test_reject_inconsistent_snapshot_metadata(
    snapshot_batch: tuple[pd.DataFrame, pd.DataFrame],
    column: str,
    value: str | time | datetime,
) -> None:
    records, inventory = snapshot_batch

    invalid = records.copy(deep=True)

    values = [
        value if snapshot == "revision.html" else original
        for snapshot, original in zip(
            invalid["source_snapshot"],
            invalid[column],
            strict=True,
        )
    ]

    invalid[column] = pd.Series(
        values,
        index=invalid.index,
        dtype=invalid[column].dtype,
    )

    with pytest.raises(
        ValueError,
        match="Snapshot metadata mismatch",
    ):
        build_versioned_batch(invalid, inventory)


def test_reject_duplicate_extraction_event(
    snapshot_batch: tuple[pd.DataFrame, pd.DataFrame],
) -> None:
    records, inventory = snapshot_batch

    duplicate = inventory.iloc[[0]].copy()

    duplicate["source_snapshot"] = "duplicate.html"

    invalid_inventory = pd.concat(
        [inventory, duplicate],
        ignore_index=True,
    )

    with pytest.raises(
        ValueError,
        match="Duplicate extraction event identity",
    ):
        build_versioned_batch(
            records,
            invalid_inventory,
        )