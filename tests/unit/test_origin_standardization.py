import pandas as pd
import pytest

from wholesale_procurement.standardization.origin_standardization import (
    standardize_origins,
)
from wholesale_procurement.standardization.reference_data import (
    MAPPING_KEY,
    ReferenceData,
)


def build_record(
    product_name: str,
    market_code: str = "wgro",
    origin: str | None = None,
    packaging: str = "kg",
    mapping_status: str = "mapped",
) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "market_code": [market_code],
            "category_raw": [pd.NA],
            "product_name_raw": [product_name],
            "origin_raw": [origin],
            "packaging_raw": [packaging],
            "mapping_status": [mapping_status],
        },
        dtype="string",
    )


@pytest.fixture
def reference() -> ReferenceData:
    keys = pd.concat(
        [
            build_record("Apples", origin="kraj")[MAPPING_KEY],
            build_record("Oranges Spain", origin="import")[MAPPING_KEY],
            build_record("Bananas", origin="import")[MAPPING_KEY],
            build_record("Carrots")[MAPPING_KEY],
            build_record("Conflicting origin", origin="kraj")[MAPPING_KEY],
        ],
        ignore_index=True,
    )

    origins = keys.assign(
        origin_status=[
            "domestic",
            "imported",
            "imported",
            "unknown",
            "ambiguous",
        ],
        country_code=pd.Series(
            ["PL", "ES", pd.NA, pd.NA, pd.NA],
            dtype="string",
        ),
    ).astype("string")

    return ReferenceData(
        product_catalog=pd.DataFrame(),
        product_mapping=pd.DataFrame(),
        unit_mapping=pd.DataFrame(),
        origin_mapping=origins,
    )


@pytest.mark.parametrize(
    "product,origin,expected_status,expected_country",
    [
        ("Apples", "kraj", "domestic", "PL"),
        ("Oranges Spain", "import", "imported", "ES"),
        ("Bananas", "import", "imported", None),
        ("Carrots", None, "unknown", None),
        ("Conflicting origin", "kraj", "ambiguous", None),
    ],
)
def test_standardize_known_origin(
    reference,
    product,
    origin,
    expected_status,
    expected_country,
):
    source = build_record(product, origin=origin)

    result = standardize_origins(source, reference)

    assert result.loc[0, "origin_status"] == expected_status
    assert result.loc[0, "origin_mapping_source"] == "reference"

    if expected_country is None:
        assert pd.isna(result.loc[0, "country_code"])
    else:
        assert result.loc[0, "country_code"] == expected_country


def test_unknown_origin_mapping(reference):
    source = build_record("New product")

    result = standardize_origins(source, reference)

    assert result.loc[0, "origin_status"] == "unknown"
    assert result.loc[0, "origin_mapping_source"] == "not_found"
    assert pd.isna(result.loc[0, "country_code"])


def test_require_exact_mapping_key(reference):
    source = build_record(
        "Apples",
        origin="kraj",
        packaging="5 kg",
    )

    result = standardize_origins(source, reference)

    assert result.loc[0, "origin_status"] == "unknown"
    assert result.loc[0, "origin_mapping_source"] == "not_found"
    assert pd.isna(result.loc[0, "country_code"])


@pytest.mark.parametrize(
    "product,origin",
    [
        ("Information row", None),
        ("Apples", "kraj"),
    ],
)
def test_skip_out_of_scope_record(reference, product, origin):
    source = build_record(
        product,
        origin=origin,
        mapping_status="out_of_scope",
    )

    result = standardize_origins(source, reference)

    assert pd.isna(result.loc[0, "origin_status"])
    assert pd.isna(result.loc[0, "country_code"])
    assert result.loc[0, "origin_mapping_source"] == "scope_rule"


def test_reject_duplicate_origin_mapping(reference):
    duplicated_origins = pd.concat(
        [
            reference.origin_mapping,
            reference.origin_mapping.iloc[[0]],
        ],
        ignore_index=True,
    )

    invalid_reference = ReferenceData(
        product_catalog=reference.product_catalog,
        product_mapping=reference.product_mapping,
        unit_mapping=reference.unit_mapping,
        origin_mapping=duplicated_origins,
    )

    source = build_record("Apples", origin="kraj")

    with pytest.raises(pd.errors.MergeError):
        standardize_origins(source, invalid_reference)


def test_preserve_source_records(reference):
    source = pd.concat(
        [
            build_record("Apples", origin="kraj"),
            build_record("Apples", origin="kraj"),
            build_record("Bananas", origin="import"),
            build_record("New product"),
        ],
        ignore_index=True,
    )

    original = source.copy(deep=True)

    result = standardize_origins(source, reference)

    assert len(result) == len(source)

    pd.testing.assert_frame_equal(
        result[source.columns],
        original,
    )

    pd.testing.assert_frame_equal(
        source,
        original,
    )

    for column in [
        "origin_status",
        "country_code",
        "origin_mapping_source",
    ]:
        assert str(result[column].dtype) == "string"