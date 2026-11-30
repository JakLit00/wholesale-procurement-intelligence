import pandas as pd
import pytest

from wholesale_procurement.standardization.product_mapping import (
    map_products,
)
from wholesale_procurement.standardization.reference_data import (
    MAPPING_KEY,
    ReferenceData,
)


def build_record(
    product_name: str,
    packaging: str = "kg.",
    price_range: str = "2-4",
    min_price: str | None = "2",
    max_price: str | None = "4",
    market_code: str = "targpiast",
) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "market_code": [market_code],
            "category_raw": [pd.NA],
            "product_name_raw": [product_name],
            "origin_raw": [pd.NA],
            "packaging_raw": [packaging],
            "price_range_raw": [price_range],
            "min_price_raw": [min_price],
            "max_price_raw": [max_price],
        },
        dtype="string",
    )


@pytest.fixture
def reference() -> ReferenceData:
    keys = pd.concat(
        [
            build_record("Jablka")[MAPPING_KEY],
            build_record("Bazylia", packaging="szt.")[MAPPING_KEY],
            build_record("Unknown product")[MAPPING_KEY],
        ],
        ignore_index=True,
    )

    mapping = keys.assign(
        canonical_product_code=pd.Series(
            ["apple", "basil", pd.NA],
            dtype="string",
        ),
        mapping_status=["mapped", "mapped", "unmapped"],
        mapping_confidence=["high", "medium", "low"],
        requires_manual_review=["False", "True", "True"],
    ).astype("string")

    catalog = pd.DataFrame(
        {
            "canonical_product_code": ["apple", "basil"],
            "canonical_product_name_pl": ["Jablko", "Bazylia"],
            "canonical_product_name_en": ["Apple", "Basil"],
            "product_category": ["fruit", "herbs"],
            "product_family": ["apple", "basil"],
            "product_variety": ["unspecified", "unspecified"],
        },
        dtype="string",
    )

    return ReferenceData(
        product_catalog=catalog,
        product_mapping=mapping,
        unit_mapping=pd.DataFrame(),
        origin_mapping=pd.DataFrame(),
    )


def test_map_known_product(reference):
    result = map_products(
        build_record("Jablka"),
        reference,
    )

    assert result.loc[0, "canonical_product_code"] == "apple"
    assert result.loc[0, "canonical_product_name_en"] == "Apple"
    assert result.loc[0, "product_category"] == "fruit"
    assert result.loc[0, "mapping_status"] == "mapped"
    assert result.loc[0, "mapping_confidence"] == "high"
    assert result.loc[0, "mapping_source"] == "reference"
    assert not result.loc[0, "requires_manual_review"]


def test_preserve_manual_review(reference):
    result = map_products(
        build_record("Bazylia", packaging="szt."),
        reference,
    )

    assert result.loc[0, "canonical_product_code"] == "basil"
    assert result.loc[0, "mapping_status"] == "mapped"
    assert result.loc[0, "mapping_confidence"] == "medium"
    assert result.loc[0, "requires_manual_review"]


def test_known_unmapped_product(reference):
    result = map_products(
        build_record("Unknown product"),
        reference,
    )

    assert result.loc[0, "mapping_status"] == "unmapped"
    assert result.loc[0, "mapping_source"] == "reference"
    assert pd.isna(result.loc[0, "canonical_product_code"])
    assert result.loc[0, "requires_manual_review"]


def test_new_product(reference):
    result = map_products(
        build_record("New product"),
        reference,
    )

    assert result.loc[0, "mapping_status"] == "unmapped"
    assert result.loc[0, "mapping_source"] == "not_found"
    assert result.loc[0, "mapping_confidence"] == "low"
    assert pd.isna(result.loc[0, "canonical_product_code"])
    assert result.loc[0, "requires_manual_review"]


def test_require_exact_mapping_key(reference):
    result = map_products(
        build_record("Jablka", packaging="5 kg."),
        reference,
    )

    assert result.loc[0, "mapping_status"] == "unmapped"
    assert result.loc[0, "mapping_source"] == "not_found"


@pytest.mark.parametrize(
    "product_name",
    [
        "Owoce suszone  informacja  pod nr tel.000 000 000",
        "Ryby   inf. pod tel.  000000000",
    ],
)
def test_classify_information_row(reference, product_name):
    source = build_record(
        product_name,
        packaging="-",
        price_range="-",
        min_price=None,
        max_price=None,
    )

    result = map_products(source, reference)

    assert result.loc[0, "mapping_status"] == "out_of_scope"
    assert result.loc[0, "mapping_source"] == "scope_rule"
    assert result.loc[0, "mapping_confidence"] == "high"
    assert pd.isna(result.loc[0, "canonical_product_code"])
    assert not result.loc[0, "requires_manual_review"]


@pytest.mark.parametrize(
    "product_name,market_code,price_range",
    [
        ("Ryby", "targpiast", "-"),
        ("Ryby inf. pod tel. 000000000", "wgro", "-"),
        ("Ryby inf. pod tel. 000000000", "targpiast", "2-4"),
    ],
)
def test_do_not_exclude_other_rows(
    reference,
    product_name,
    market_code,
    price_range,
):
    source = build_record(
        product_name,
        packaging="-",
        price_range=price_range,
        min_price=None,
        max_price=None,
        market_code=market_code,
    )

    result = map_products(source, reference)

    assert result.loc[0, "mapping_status"] == "unmapped"
    assert result.loc[0, "requires_manual_review"]


def test_preserve_source_records(reference):
    source = pd.concat(
        [
            build_record("Jablka"),
            build_record("Jablka"),
            build_record("New product"),
        ],
        ignore_index=True,
    )

    original = source.copy(deep=True)

    result = map_products(source, reference)

    assert len(result) == len(source)

    pd.testing.assert_frame_equal(
        result[source.columns],
        original,
    )

    pd.testing.assert_frame_equal(
        source,
        original,
    )

    assert str(result["requires_manual_review"].dtype) == "boolean"