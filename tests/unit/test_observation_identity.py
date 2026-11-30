import re
from datetime import UTC, date, datetime, time

import pandas as pd
import pytest

from wholesale_procurement.versioning.observations import (
    assign_observation_ids,
    build_raw_row_hash,
)

HASH_A = "a" * 64
HASH_B = "b" * 64

EXTRACTED_AT = datetime(
    2026, 11, 30, 10, tzinfo=UTC
)


def make_record(
    **overrides: object,
) -> dict[str, object]:
    record: dict[str, object] = {
        "market_code": "targpiast",
        "publication_id": "targpiast:1411",
        "publication_date": date(2026, 11, 27),
        "publication_time": time(8, 32, 36),
        "content_hash": HASH_A,
        "extracted_at": EXTRACTED_AT,
        "source_snapshot": "snapshot_a.html",
        "category_raw": "Vegetables",
        "product_name_raw": "Potatoes",
        "origin_raw": None,
        "packaging_raw": "1 kg",
        "price_range_raw": "2 - 3",
        "min_price_raw": "2",
        "max_price_raw": "3",
    }

    return record | overrides


def test_repeated_extraction_preserves_observation_id() -> None:
    records = pd.DataFrame(
        [
            make_record(),
            make_record(
                extracted_at=datetime(
                    2026, 11, 30, 11, tzinfo=UTC
                ),
                source_snapshot="snapshot_b.html",
                publication_time=time(10, 30),
            ),
        ]
    )

    result = assign_observation_ids(records)

    assert result["publication_version_id"].nunique() == 1
    assert result["raw_row_hash"].nunique() == 1
    assert result["observation_id"].nunique() == 1

    assert result["occurrence_ordinal"].tolist() == [1, 1]

    assert re.fullmatch(
        r"[a-f0-9]{64}",
        result["observation_id"].iloc[0],
    )


def test_identical_source_rows_remain_distinct() -> None:
    records = pd.DataFrame(
        [
            make_record(),
            make_record(),
            make_record(
                product_name_raw="Carrots",
            ),
        ],
        index=[5, 5, 8],
    )

    original = records.copy(deep=True)

    result = assign_observation_ids(records)

    assert len(result) == 3
    assert result.index.equals(records.index)

    assert result["raw_row_hash"].nunique() == 2
    assert result["observation_id"].is_unique

    assert result["occurrence_ordinal"].tolist() == [
        1, 2, 1,
    ]

    reordered = assign_observation_ids(
        records.iloc[::-1]
    )

    assert set(result["observation_id"]) == set(
        reordered["observation_id"]
    )

    pd.testing.assert_frame_equal(
        records,
        original,
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"content_hash": HASH_B},
        {"publication_id": "targpiast:1410"},
    ],
)
def test_different_versions_have_distinct_observations(
    overrides: dict[str, object],
) -> None:
    records = pd.DataFrame(
        [
            make_record(),
            make_record(**overrides),
        ]
    )

    result = assign_observation_ids(records)

    assert result["publication_version_id"].nunique() == 2
    assert result["raw_row_hash"].nunique() == 1
    assert result["observation_id"].nunique() == 2

    assert result["occurrence_ordinal"].tolist() == [1, 1]


def test_raw_row_hash_preserves_source_values() -> None:
    original = [
        "Vegetables",
        "Potatoes",
        None,
        "1 kg",
        "2 - 3",
        "2",
        "3",
    ]

    changed = [
        "Vegetables",
        "Potatoes",
        None,
        "1 kg",
        "2 - 3",
        "2.00",
        "3",
    ]

    assert build_raw_row_hash(original) != (
        build_raw_row_hash(changed)
    )


def test_missing_values_have_consistent_row_hash() -> None:
    values: list[object] = [
        None,
        "Potatoes",
        None,
        "1 kg",
        "2 - 3",
        "2",
        "3",
    ]

    expected = build_raw_row_hash(values)

    for missing_value in (pd.NA, pd.NaT, float("nan")):
        changed = values.copy()
        changed[0] = missing_value

        assert build_raw_row_hash(changed) == expected

    # An empty source string is not equivalent to a missing value.
    changed = values.copy()
    changed[0] = ""

    assert build_raw_row_hash(changed) != expected


def test_reject_invalid_raw_value() -> None:
    records = pd.DataFrame(
        [
            make_record(
                min_price_raw=2,
            ),
        ]
    )

    with pytest.raises(
        ValueError,
        match="Raw observation values must be strings or null",
    ):
        assign_observation_ids(records)


def test_reject_missing_observation_columns() -> None:
    records = pd.DataFrame(
        [make_record()]
    ).drop(columns=["product_name_raw"])

    with pytest.raises(
        ValueError,
        match="Missing observation source columns",
    ):
        assign_observation_ids(records)


def test_empty_records_return_empty_observations() -> None:
    records = pd.DataFrame(
        columns=list(make_record())
    )

    result = assign_observation_ids(records)

    assert result.empty

    assert result.columns.tolist() == [
        *records.columns.tolist(),
        "publication_version_id",
        "raw_row_hash",
        "occurrence_ordinal",
        "observation_id",
    ]


def test_reject_already_enriched_records() -> None:
    records = pd.DataFrame(
        [make_record()]
    )

    enriched = assign_observation_ids(records)

    with pytest.raises(
        ValueError,
        match="Observation identity columns already exist",
    ):
        assign_observation_ids(enriched)