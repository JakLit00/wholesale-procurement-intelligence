from decimal import Decimal

import pandas as pd
import pytest

from wholesale_procurement.quality.price_warnings import (
    detect_price_warnings,
    summarize_price_warnings,
)


def make_records(prices: list[str]) -> pd.DataFrame:
    values = [Decimal(price) for price in prices]

    return pd.DataFrame(
        {
            "market_code": "targpiast",
            "category_raw": None,
            "product_name_raw": "Test product",
            "origin_raw": None,
            "packaging_raw": "kg.",
            "price_status": "valid",
            "quoted_price_min_pln": values,
            "quoted_price_max_pln": values,
            "quoted_price_midpoint_pln": values,
        }
    )


def test_wide_price_range_threshold() -> None:
    records = make_records(["10", "10", "10"])

    maximums = [
        Decimal("29.99"),
        Decimal("30"),
        Decimal("31"),
    ]

    records["quoted_price_max_pln"] = pd.Series(
        maximums,
        index=records.index,
        dtype="object",
    )

    records["quoted_price_midpoint_pln"] = pd.Series(
        [
            (Decimal("10") + maximum) / 2
            for maximum in maximums
        ],
        index=records.index,
        dtype="object",
    )

    warnings = detect_price_warnings(records)

    assert warnings["price_wide"].tolist() == [
        False,
        True,
        True,
    ]


def test_detects_price_outlier() -> None:
    records = make_records(
        ["9", "10", "11"] * 3 + ["9", "10", "40"]
    )

    warnings = detect_price_warnings(records)

    assert warnings["outlier_evaluated"].all()
    assert warnings["price_outlier"].sum() == 1
    assert warnings["price_outlier"].iloc[-1]


def test_insufficient_observations() -> None:
    records = make_records(
        ["9", "10", "11"] * 3 + ["10", "40"]
    )

    warnings = detect_price_warnings(records)

    assert not warnings["outlier_evaluated"].any()
    assert not warnings["price_outlier"].any()


def test_zero_mad_skips_outlier_detection() -> None:
    records = make_records(["10"] * 11 + ["100"])

    warnings = detect_price_warnings(records)

    assert not warnings["outlier_evaluated"].any()
    assert not warnings["price_outlier"].any()


@pytest.mark.parametrize(
    ("column", "different_value"),
    [
        ("market_code", "wgro"),
        ("packaging_raw", "5 kg."),
    ],
)
def test_incompatible_observations_are_not_combined(
    column: str,
    different_value: str,
) -> None:
    records = make_records(
        ["9", "10", "11"] * 3 + ["9", "10"]
    )

    separate_record = make_records(["40"])
    separate_record[column] = different_value

    combined = pd.concat(
        [records, separate_record],
        ignore_index=True,
    )

    warnings = detect_price_warnings(combined)

    # Different markets or package sizes must not complete the same series.
    assert not warnings["outlier_evaluated"].any()
    assert not warnings["price_outlier"].any()


def test_warning_summary_preserves_duplicate_indexes() -> None:
    records = make_records(["20", "20"])

    records["price_status"] = ["valid", "invalid"]

    records["quoted_price_min_pln"] = pd.Series(
        [Decimal("10"), None],
        index=records.index,
        dtype="object",
    )

    records["quoted_price_max_pln"] = pd.Series(
        [Decimal("30"), None],
        index=records.index,
        dtype="object",
    )

    records["quoted_price_midpoint_pln"] = pd.Series(
        [Decimal("20"), None],
        index=records.index,
        dtype="object",
    )

    records.index = pd.Index([5, 5])
    original = records.copy(deep=True)

    warnings = detect_price_warnings(records)
    summary = summarize_price_warnings(records)

    assert warnings.index.equals(records.index)
    assert warnings["price_wide"].tolist() == [True, False]

    assert summary == {
        "wide_price_ranges": 1,
        "price_outliers": 0,
        "warning_events": 1,
        "records_with_warnings": 1,
        "outlier_evaluated_records": 0,
        "outlier_not_evaluated_records": 1,
    }

    pd.testing.assert_frame_equal(records, original)