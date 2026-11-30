from datetime import UTC, date, datetime, time
from decimal import Decimal

import pandas as pd
import pytest

from wholesale_procurement.standardization.pipeline import (
    standardize_records,
)
from wholesale_procurement.standardization.reference_data import (
    MAPPING_KEY,
    ReferenceData,
)
from wholesale_procurement.standardization.source_records import (
    align_source_records,
)


@pytest.fixture
def source_records() -> pd.DataFrame:
    source = pd.DataFrame(
        {
            "market_code": ["targpiast"] * 4,
            "source_url": ["https://example.com/prices"] * 4,
            "publication_id": ["targpiast:1"] * 4,
            "publication_date": [date(2026, 11, 30)] * 4,
            "publication_time": [time(8, 30)] * 4,
            "extracted_at": [
                datetime(2026, 11, 30, 10, 0, tzinfo=UTC)
            ] * 4,
            "content_hash": ["a" * 64] * 4,
            "product_name_raw": [
                "Potatoes PL",
                "Potatoes PL",
                "New product",
                "Ryby inf. pod tel. 000000000",
            ],
            "packaging_raw": [
                "15 kg",
                "15 kg",
                "5 kg",
                "-",
            ],
            "price_range_raw": [
                "30-45",
                "-",
                "10-20",
                "-",
            ],
            "min_price_raw": [
                "30",
                pd.NA,
                "10",
                pd.NA,
            ],
            "max_price_raw": [
                "45",
                pd.NA,
                "20",
                pd.NA,
            ],
        }
    )

    return align_source_records(
        source,
        "targpiast",
        "data/raw/example.html",
    )


@pytest.fixture
def reference(source_records) -> ReferenceData:
    keys = source_records.loc[[0], MAPPING_KEY].copy()

    catalog = pd.DataFrame(
        {
            "canonical_product_code": ["potato"],
            "canonical_product_name_pl": ["Ziemniak"],
            "canonical_product_name_en": ["Potato"],
            "product_category": ["vegetable"],
            "product_family": ["potato"],
            "product_variety": ["unspecified"],
        },
        dtype="string",
    )

    products = keys.assign(
        canonical_product_code="potato",
        mapping_status="mapped",
        mapping_confidence="high",
        requires_manual_review="False",
    ).astype("string")

    units = keys.assign(
        standard_unit="kg",
        quantity_in_standard_unit="15",
        price_basis_quantity="15",
        price_basis="quoted_quantity",
        unit_mapping_status="mapped",
    ).astype("string")

    units["unit_mapping_reason"] = pd.Series(
        pd.NA,
        index=units.index,
        dtype="string",
    )

    origins = keys.assign(
        origin_status="domestic",
        country_code="PL",
    ).astype("string")

    return ReferenceData(
        product_catalog=catalog,
        product_mapping=products,
        unit_mapping=units,
        origin_mapping=origins,
    )


def test_standardize_records(source_records, reference):
    original = source_records.copy(deep=True)

    result = standardize_records(
        source_records,
        reference,
    )

    assert result.shape == (4, 44)

    assert result["mapping_status"].tolist() == [
        "mapped",
        "mapped",
        "unmapped",
        "out_of_scope",
    ]

    assert result["price_status"].tolist() == [
        "valid",
        "missing",
        "valid",
        "out_of_scope",
    ]

    assert result["conversion_status"].tolist() == [
        "converted",
        "price_unavailable",
        "unit_unresolved",
        "out_of_scope",
    ]

    assert result.loc[0, "canonical_product_code"] == "potato"
    assert result.loc[0, "standard_unit"] == "kg"

    assert result.loc[
        0, "standard_price_min_pln"
    ] == Decimal("2")

    assert result.loc[
        0, "standard_price_max_pln"
    ] == Decimal("3")

    assert result.loc[
        0, "standard_price_midpoint_pln"
    ] == Decimal("2.5")

    assert result.loc[0, "country_code"] == "PL"
    assert result.loc[1, "country_code"] == "PL"

    assert result.loc[2, "origin_status"] == "unknown"
    assert pd.isna(result.loc[2, "country_code"])

    assert pd.isna(result.loc[3, "origin_status"])
    assert pd.isna(result.loc[3, "country_code"])

    pd.testing.assert_frame_equal(
        result[source_records.columns],
        original,
    )

    pd.testing.assert_frame_equal(
        source_records,
        original,
    )


def test_reject_empty_records(source_records, reference):
    empty = source_records.iloc[0:0]

    with pytest.raises(ValueError, match="Source records are empty"):
        standardize_records(empty, reference)


def test_reject_missing_source_column(source_records, reference):
    invalid = source_records.drop(columns=["market_code"])

    with pytest.raises(ValueError, match="Invalid source record schema"):
        standardize_records(invalid, reference)


def test_reject_already_standardized_records(
    source_records,
    reference,
):
    standardized = standardize_records(
        source_records,
        reference,
    )

    with pytest.raises(ValueError, match="Invalid source record schema"):
        standardize_records(standardized, reference)