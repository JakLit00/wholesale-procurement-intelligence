from dataclasses import replace
from datetime import UTC, date, datetime, time

import pandas as pd
import pytest

from wholesale_procurement.standardization.source_records import (
    COMMON_COLUMNS,
)
from wholesale_procurement.storage.observations import (
    attach_observation_identity,
)
from wholesale_procurement.versioning.pipeline import (
    VersioningResult,
    build_versioned_batch,
)


@pytest.fixture
def versioned_batch() -> VersioningResult:
    metadata: dict[str, object] = {
        "market_code": "targpiast",
        "source_url": "https://example.invalid/prices",
        "publication_id": "targpiast:1411",
        "publication_date": date(2026, 11, 27),
        "publication_time": time(8, 32, 36),
        "extracted_at": datetime(
            2026, 11, 30, 10, tzinfo=UTC
        ),
        "content_hash": "a" * 64,
        "source_snapshot": "test_snapshot.html",
    }

    first = metadata | {
        "category_raw": "Vegetables",
        "product_name_raw": "Potatoes",
        "origin_raw": None,
        "packaging_raw": "1 kg",
        "price_range_raw": "2 - 3",
        "min_price_raw": "2",
        "max_price_raw": "3",
    }

    second = first | {
        "product_name_raw": "Carrots",
        "price_range_raw": "4 - 5",
        "min_price_raw": "4",
        "max_price_raw": "5",
    }

    records = pd.DataFrame(
        [first, second]
    )[COMMON_COLUMNS]

    inventory = pd.DataFrame(
        [
            metadata | {
                "record_count": len(records),
            }
        ]
    )

    return build_versioned_batch(
        records,
        inventory,
    )


@pytest.fixture
def standardized(
    versioned_batch: VersioningResult,
) -> pd.DataFrame:
    # Use a minimal frame to isolate identity enrichment from standardization.
    return versioned_batch.observations[
        COMMON_COLUMNS
    ].assign(
        mapping_status="mapped"
    )


def test_attach_observation_identity(
    standardized: pd.DataFrame,
    versioned_batch: VersioningResult,
) -> None:
    original = standardized.copy(deep=True)

    enriched = attach_observation_identity(
        standardized,
        versioned_batch,
    )

    assert len(enriched) == len(standardized)
    assert enriched.index.equals(standardized.index)

    assert enriched["observation_id"].is_unique

    assert enriched["observation_id"].equals(
        versioned_batch.observations["observation_id"]
    )

    assert enriched["extraction_event_id"].nunique() == 1

    assert enriched["extraction_event_id"].isin(
        versioned_batch.extraction_events[
            "extraction_event_id"
        ]
    ).all()

    assert enriched["mapping_status"].eq("mapped").all()

    pd.testing.assert_frame_equal(
        standardized,
        original,
    )

    pd.testing.assert_frame_equal(
        enriched[standardized.columns],
        standardized,
    )


def test_reject_reordered_source_records(
    standardized: pd.DataFrame,
    versioned_batch: VersioningResult,
) -> None:
    reordered = standardized.iloc[::-1].reset_index(
        drop=True
    )

    with pytest.raises(
        ValueError,
        match="Observation source record alignment mismatch",
    ):
        attach_observation_identity(
            reordered,
            versioned_batch,
        )


def test_reject_mismatched_index(
    standardized: pd.DataFrame,
    versioned_batch: VersioningResult,
) -> None:
    invalid = standardized.copy()
    invalid.index = pd.Index([10, 20])

    with pytest.raises(
        ValueError,
        match="Observation index alignment mismatch",
    ):
        attach_observation_identity(
            invalid,
            versioned_batch,
        )


def test_reject_missing_extraction_event(
    standardized: pd.DataFrame,
    versioned_batch: VersioningResult,
) -> None:
    invalid = replace(
        versioned_batch,
        extraction_events=(
            versioned_batch.extraction_events.iloc[:0]
        ),
    )

    with pytest.raises(
        ValueError,
        match="Missing extraction event reference",
    ):
        attach_observation_identity(
            standardized,
            invalid,
        )


def test_reject_duplicate_extraction_reference(
    standardized: pd.DataFrame,
    versioned_batch: VersioningResult,
) -> None:
    events = pd.concat(
        [
            versioned_batch.extraction_events,
            versioned_batch.extraction_events,
        ],
        ignore_index=True,
    )

    invalid = replace(
        versioned_batch,
        extraction_events=events,
    )

    with pytest.raises(
        ValueError,
        match="Duplicate extraction snapshot reference",
    ):
        attach_observation_identity(
            standardized,
            invalid,
        )


def test_reject_extraction_version_mismatch(
    standardized: pd.DataFrame,
    versioned_batch: VersioningResult,
) -> None:
    events = versioned_batch.extraction_events.assign(
        publication_version_id="b" * 64
    )

    invalid = replace(
        versioned_batch,
        extraction_events=events,
    )

    with pytest.raises(
        ValueError,
        match="Extraction event version mismatch",
    ):
        attach_observation_identity(
            standardized,
            invalid,
        )


def test_reject_duplicate_observation_identity(
    standardized: pd.DataFrame,
    versioned_batch: VersioningResult,
) -> None:
    observations = versioned_batch.observations.assign(
        observation_id="c" * 64
    )

    invalid = replace(
        versioned_batch,
        observations=observations,
    )

    with pytest.raises(
        ValueError,
        match="Invalid observation identities",
    ):
        attach_observation_identity(
            standardized,
            invalid,
        )