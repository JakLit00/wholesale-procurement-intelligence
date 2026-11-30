from decimal import Decimal

import pandas as pd
import pytest

from wholesale_procurement.standardization.reference_data import (
    MAPPING_KEY,
    ReferenceData,
)
from wholesale_procurement.standardization.unit_normalization import (
    normalize_units,
)


def build_record(
    product_name: str,
    packaging: str,
    minimum: str = "10",
    maximum: str = "20",
    price_status: str = "valid",
    mapping_status: str = "mapped",
) -> pd.DataFrame:
    result = pd.DataFrame(
        {
            "market_code": ["targpiast"],
            "category_raw": [pd.NA],
            "product_name_raw": [product_name],
            "origin_raw": [pd.NA],
            "packaging_raw": [packaging],
            "mapping_status": [mapping_status],
            "price_status": [price_status],
        },
        dtype="string",
    )

    minimum_value = Decimal(minimum)
    maximum_value = Decimal(maximum)

    if price_status == "valid":
        result["quoted_price_min_pln"] = pd.Series(
            [minimum_value],
            index=result.index,
            dtype="object",
        )

        result["quoted_price_max_pln"] = pd.Series(
            [maximum_value],
            index=result.index,
            dtype="object",
        )

        result["quoted_price_midpoint_pln"] = pd.Series(
            [(minimum_value + maximum_value) / Decimal("2")],
            index=result.index,
            dtype="object",
        )
    else:
        for column in [
            "quoted_price_min_pln",
            "quoted_price_max_pln",
            "quoted_price_midpoint_pln",
        ]:
            result[column] = pd.Series(
                [None],
                index=result.index,
                dtype="object",
            )

    return result

@pytest.fixture
def reference() -> ReferenceData:
    keys = pd.concat(
        [
            build_record("Potatoes", "15 kg")[MAPPING_KEY],
            build_record("Raspberries", "250g")[MAPPING_KEY],
            build_record("Eggs", "18 szt")[MAPPING_KEY],
            build_record("Water", "5 l")[MAPPING_KEY],
            build_record("Pumpkin seeds", "5 kg.")[MAPPING_KEY],
            build_record("Basil", "szt.")[MAPPING_KEY],
        ],
        ignore_index=True,
    )

    units = keys.assign(
        standard_unit=[
            "kg",
            "kg",
            "piece",
            "l",
            "kg",
            "piece",
        ],
        quantity_in_standard_unit=[
            "15",
            "0.25",
            "18",
            "5",
            "5",
            "1",
        ],
        price_basis_quantity=pd.Series(
            ["15", "0.25", "18", "5", "1", pd.NA],
            dtype="string",
        ),
        price_basis=[
            "quoted_quantity",
            "quoted_quantity",
            "quoted_quantity",
            "quoted_quantity",
            "per_kg",
            "unknown",
        ],
        unit_mapping_status=[
            "mapped",
            "mapped",
            "mapped",
            "mapped",
            "manual_override",
            "conditional",
        ],
        unit_mapping_reason=pd.Series(
            [
                pd.NA,
                pd.NA,
                pd.NA,
                pd.NA,
                "Unconfirmed price per kg assumption.",
                "Ambiguous sale unit.",
            ],
            dtype="string",
        ),
    ).astype("string")

    return ReferenceData(
        product_catalog=pd.DataFrame(),
        product_mapping=pd.DataFrame(),
        unit_mapping=units,
        origin_mapping=pd.DataFrame(),
    )


@pytest.mark.parametrize(
    "product,packaging,minimum,maximum,expected_min,expected_max,unit",
    [
        (
            "Potatoes",
            "15 kg",
            "30",
            "45",
            "2",
            "3",
            "kg",
        ),
        (
            "Raspberries",
            "250g",
            "5",
            "8",
            "20",
            "32",
            "kg",
        ),
        (
            "Eggs",
            "18 szt",
            "18",
            "36",
            "1",
            "2",
            "piece",
        ),
        (
            "Water",
            "5 l",
            "10",
            "15",
            "2",
            "3",
            "l",
        ),
    ],
)
def test_convert_standard_prices(
    reference,
    product,
    packaging,
    minimum,
    maximum,
    expected_min,
    expected_max,
    unit,
):
    source = build_record(
        product,
        packaging,
        minimum,
        maximum,
    )

    result = normalize_units(source, reference)

    assert result.loc[0, "standard_unit"] == unit
    assert result.loc[0, "conversion_status"] == "converted"

    assert result.loc[
        0, "standard_price_min_pln"
    ] == Decimal(expected_min)

    assert result.loc[
        0, "standard_price_max_pln"
    ] == Decimal(expected_max)

    assert result.loc[
        0, "standard_price_midpoint_pln"
    ] == (
        Decimal(expected_min) + Decimal(expected_max)
    ) / Decimal("2")


def test_manual_price_basis_override(reference):
    # The per-kg basis is an explicit assumption, not a confirmed source fact.
    source = build_record(
        "Pumpkin seeds",
        "5 kg.",
        "20",
        "24",
    )

    result = normalize_units(source, reference)

    assert result.loc[
        0, "quantity_in_standard_unit"
    ] == Decimal("5")

    assert result.loc[
        0, "price_basis_quantity"
    ] == Decimal("1")

    assert result.loc[
        0, "standard_price_min_pln"
    ] == Decimal("20")

    assert result.loc[
        0, "standard_price_max_pln"
    ] == Decimal("24")

    assert result.loc[
        0, "conversion_status"
    ] == "converted_with_override"


def test_do_not_convert_conditional_unit(reference):
    source = build_record("Basil", "szt.")

    result = normalize_units(source, reference)

    assert result.loc[
        0, "unit_mapping_status"
    ] == "conditional"

    assert result.loc[
        0, "conversion_status"
    ] == "unit_unresolved"

    assert pd.isna(
        result.loc[0, "standard_price_min_pln"]
    )

    assert pd.isna(
        result.loc[0, "price_basis_quantity"]
    )


def test_unknown_unit_mapping(reference):
    source = build_record("Potatoes", "unknown package")

    result = normalize_units(source, reference)

    assert result.loc[
        0, "unit_mapping_status"
    ] == "not_found"

    assert result.loc[
        0, "conversion_status"
    ] == "unit_unresolved"

    assert pd.isna(
        result.loc[0, "standard_price_min_pln"]
    )


@pytest.mark.parametrize("price_status", ["missing", "invalid"])
def test_do_not_convert_unavailable_price(
    reference,
    price_status,
):
    source = build_record(
        "Potatoes",
        "15 kg",
        price_status=price_status,
    )

    result = normalize_units(source, reference)

    assert result.loc[
        0, "unit_mapping_status"
    ] == "mapped"

    assert result.loc[
        0, "conversion_status"
    ] == "price_unavailable"

    assert result.loc[
        0, "price_basis_quantity"
    ] == Decimal("15")

    assert pd.isna(
        result.loc[0, "standard_price_min_pln"]
    )


def test_skip_out_of_scope_record(reference):
    source = build_record(
        "Information row",
        "-",
        price_status="out_of_scope",
        mapping_status="out_of_scope",
    )

    result = normalize_units(source, reference)

    assert result.loc[
        0, "unit_mapping_status"
    ] == "out_of_scope"

    assert result.loc[
        0, "conversion_status"
    ] == "out_of_scope"

    assert pd.isna(
        result.loc[0, "standard_price_min_pln"]
    )


def test_convert_price_for_unmapped_product(reference):
    source = build_record(
        "Potatoes",
        "15 kg",
        "30",
        "45",
        mapping_status="unmapped",
    )

    result = normalize_units(source, reference)

    assert result.loc[0, "mapping_status"] == "unmapped"
    assert result.loc[0, "conversion_status"] == "converted"

    assert result.loc[
        0, "standard_price_min_pln"
    ] == Decimal("2")


def test_reject_non_decimal_price(reference):
    source = build_record("Potatoes", "15 kg")
    source["quoted_price_min_pln"] = 10.0

    with pytest.raises(ValueError, match="Expected a decimal price"):
        normalize_units(source, reference)


def test_preserve_source_records(reference):
    source = pd.concat(
        [
            build_record("Potatoes", "15 kg"),
            build_record("Potatoes", "15 kg"),
            build_record("Basil", "szt."),
            build_record("Unknown product", "kg"),
        ],
        ignore_index=True,
    )

    original = source.copy(deep=True)

    result = normalize_units(source, reference)

    assert len(result) == len(source)

    pd.testing.assert_frame_equal(
        result[source.columns],
        original,
    )

    pd.testing.assert_frame_equal(
        source,
        original,
    )