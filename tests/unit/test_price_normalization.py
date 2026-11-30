from decimal import Decimal

import pandas as pd
import pytest

from wholesale_procurement.standardization.price_normalization import (
    normalize_prices,
    parse_source_price,
)


@pytest.mark.parametrize(
    "market,price_range,minimum,maximum,expected_min,expected_max,kind",
    [
        (
            "targpiast",
            "2,50–4,00",
            None,
            None,
            "2.50",
            "4.00",
            "range",
        ),
        (
            "targpiast",
            "23.00",
            None,
            None,
            "23.00",
            "23.00",
            "single",
        ),
        (
            "targpiast",
            "2-2",
            None,
            None,
            "2",
            "2",
            "range",
        ),
        (
            "zjazdowa",
            None,
            "2,50",
            "4,00",
            "2.50",
            "4.00",
            "range",
        ),
        (
            "elizowka",
            None,
            "21.00 zł",
            "23.00 zł",
            "21.00",
            "23.00",
            "range",
        ),
        (
            "wgro",
            None,
            "2.5",
            "2.5",
            "2.5",
            "2.5",
            "range",
        ),
        (
            "targpiast",
            "5—7",
            None,
            None,
            "5",
            "7",
            "range",
        ),
    ],
)
def test_parse_valid_price(
    market,
    price_range,
    minimum,
    maximum,
    expected_min,
    expected_max,
    kind,
):
    result = parse_source_price(
        market,
        price_range,
        minimum,
        maximum,
        "mapped",
    )

    expected_minimum = Decimal(expected_min)
    expected_maximum = Decimal(expected_max)

    assert result.status == "valid"
    assert result.kind == kind
    assert result.minimum == expected_minimum
    assert result.maximum == expected_maximum

    assert result.midpoint == (
        expected_minimum + expected_maximum
    ) / Decimal("2")

    assert result.issue is None


@pytest.mark.parametrize(
    "market,price_range,minimum,maximum,issue",
    [
        (
            "targpiast",
            "14-13",
            None,
            None,
            "reversed_price_range",
        ),
        (
            "zjazdowa",
            None,
            "14",
            "13",
            "reversed_price_range",
        ),
        (
            "targpiast",
            "8,00-`4,00",
            None,
            None,
            "invalid_price_format",
        ),
        (
            "targpiast",
            "12,0016,00",
            None,
            None,
            "invalid_price_format",
        ),
        (
            "targpiast",
            "-5",
            None,
            None,
            "negative_price",
        ),
        (
            "targpiast",
            "-5--2",
            None,
            None,
            "negative_price",
        ),
        (
            "targpiast",
            "0-5",
            None,
            None,
            "zero_price",
        ),
        (
            "wgro",
            None,
            "2",
            None,
            "incomplete_price_range",
        ),
        (
            "wgro",
            None,
            "abc",
            "5",
            "invalid_price_format",
        ),
        (
            "wgro",
            None,
            "2 zł",
            "5 zł",
            "invalid_price_format",
        ),
    ],
)
def test_parse_invalid_price(
    market,
    price_range,
    minimum,
    maximum,
    issue,
):
    result = parse_source_price(
        market,
        price_range,
        minimum,
        maximum,
        "mapped",
    )

    assert result.status == "invalid"
    assert result.issue == issue
    assert result.minimum is None
    assert result.maximum is None
    assert result.midpoint is None


@pytest.mark.parametrize(
    "market,price_range,minimum,maximum",
    [
        ("targpiast", "-", None, None),
        ("targpiast", pd.NA, None, None),
        ("targpiast", "", None, None),
        ("elizowka", None, "-", pd.NA),
    ],
)
def test_parse_missing_price(
    market,
    price_range,
    minimum,
    maximum,
):
    result = parse_source_price(
        market,
        price_range,
        minimum,
        maximum,
        "mapped",
    )

    assert result.status == "missing"
    assert result.issue == "price_missing"
    assert result.minimum is None
    assert result.maximum is None
    assert result.midpoint is None


def test_skip_out_of_scope_price():
    result = parse_source_price(
        "targpiast",
        "-",
        None,
        None,
        "out_of_scope",
    )

    assert result.status == "out_of_scope"
    assert result.issue is None
    assert result.minimum is None


def test_normalize_prices_preserves_source_data():
    records = pd.DataFrame(
        {
            "market_code": ["targpiast"] * 4,
            "price_range_raw": [
                "2,50-4,00",
                "23,00",
                "14-13",
                "-",
            ],
            "min_price_raw": [
                "2,50",
                pd.NA,
                "14",
                pd.NA,
            ],
            "max_price_raw": [
                "4,00",
                pd.NA,
                "13",
                pd.NA,
            ],
            "mapping_status": [
                "mapped",
                "unmapped",
                "mapped",
                "out_of_scope",
            ],
        },
        dtype="string",
    )

    original = records.copy(deep=True)

    result = normalize_prices(records)

    assert len(result) == len(records)

    assert result["price_status"].tolist() == [
        "valid",
        "valid",
        "invalid",
        "out_of_scope",
    ]

    assert result.loc[
        0, "quoted_price_midpoint_pln"
    ] == Decimal("3.25")

    assert result.loc[
        1, "quoted_price_min_pln"
    ] == Decimal("23.00")

    assert result.loc[1, "price_kind"] == "single"

    assert pd.isna(
        result.loc[2, "quoted_price_min_pln"]
    )

    pd.testing.assert_frame_equal(
        result[records.columns],
        original,
    )

    pd.testing.assert_frame_equal(
        records,
        original,
    )

@pytest.mark.parametrize(
    "value",
    [
        None,
        float("nan"),
        pd.NaT,
    ],
)
def test_parse_missing_scalar_price(value):
    result = parse_source_price(
        "targpiast",
        value,
        None,
        None,
        "mapped",
    )

    assert result.status == "missing"
    assert result.issue == "price_missing"


@pytest.mark.parametrize(
    "value",
    [
        123,
        ["2", "4"],
    ],
)
def test_reject_unexpected_price_type(value):
    result = parse_source_price(
        "targpiast",
        value,
        None,
        None,
        "mapped",
    )

    assert result.status == "invalid"
    assert result.issue == "invalid_price_format"