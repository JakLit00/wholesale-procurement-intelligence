from pathlib import Path

import pandas as pd
import pytest

from wholesale_procurement.standardization.reference_data import (
    load_reference_data,
)

READ_OPTIONS = {
    "dtype": "string",
    "encoding": "utf-8-sig",
    "keep_default_na": False,
    "na_values": [r"\N"],
}


def write_csv(df: pd.DataFrame, path: Path) -> None:
    df.to_csv(
        path,
        index=False,
        encoding="utf-8-sig",
        na_rep=r"\N",
    )


@pytest.fixture
def reference_directory(tmp_path: Path) -> Path:
    keys = pd.DataFrame(
        {
            "market_code": ["targpiast"] * 4,
            "category_raw": [pd.NA] * 4,
            "product_name_raw": [
                "Jablka",
                "Bazylia",
                "Pestki dyni",
                "Unknown product",
            ],
            "origin_raw": [pd.NA] * 4,
            "packaging_raw": [
                "kg.",
                "szt.",
                "5 kg.",
                "kg.",
            ],
        }
    )

    catalog = pd.DataFrame(
        {
            "canonical_product_code": [
                "apple",
                "basil",
                "pumpkin_seed",
            ],
            "canonical_product_name_pl": [
                "Jablko",
                "Bazylia",
                "Pestki dyni",
            ],
            "canonical_product_name_en": [
                "Apple",
                "Basil",
                "Pumpkin seed",
            ],
            "product_category": [
                "fruit",
                "herbs",
                "nuts_seeds",
            ],
            "product_family": [
                "apple",
                "basil",
                "pumpkin",
            ],
            "product_variety": [
                "unspecified",
                "unspecified",
                "unspecified",
            ],
        }
    )

    product_mapping = keys.assign(
        canonical_product_code=pd.Series(
            ["apple", "basil", "pumpkin_seed", pd.NA],
            dtype="string",
        ),
        mapping_status=[
            "mapped",
            "mapped",
            "mapped",
            "unmapped",
        ],
        mapping_confidence=[
            "high",
            "medium",
            "high",
            "low",
        ],
        requires_manual_review=[
            "False",
            "True",
            "False",
            "True",
        ],
    )

    unit_mapping = keys.assign(
        standard_unit=["kg", "piece", "kg", "kg"],
        quantity_in_standard_unit=["1", "1", "5", "1"],
        price_basis_quantity=pd.Series(
            ["1", pd.NA, "1", "1"],
            dtype="string",
        ),
        price_basis=[
            "quoted_quantity",
            "unknown",
            "per_kg",
            "quoted_quantity",
        ],
        unit_mapping_status=[
            "mapped",
            "conditional",
            "manual_override",
            "mapped",
        ],
        unit_mapping_reason=pd.Series(
            [
                pd.NA,
                "Unknown sale unit.",
                "Unconfirmed price per kg assumption.",
                pd.NA,
            ],
            dtype="string",
        ),
    )

    origin_mapping = keys.assign(
        origin_status=[
            "domestic",
            "unknown",
            "imported",
            "ambiguous",
        ],
        country_code=pd.Series(
            ["PL", pd.NA, pd.NA, pd.NA],
            dtype="string",
        ),
    )

    files = {
        "product_catalog.csv": catalog,
        "product_mapping.csv": product_mapping,
        "unit_mapping.csv": unit_mapping,
        "origin_mapping.csv": origin_mapping,
    }

    for filename, frame in files.items():
        write_csv(frame, tmp_path / filename)

    return tmp_path


def test_load_reference_data(reference_directory):
    reference = load_reference_data(reference_directory)

    assert len(reference.product_catalog) == 3
    assert len(reference.product_mapping) == 4
    assert len(reference.unit_mapping) == 4
    assert len(reference.origin_mapping) == 4

    assert reference.product_mapping["category_raw"].isna().all()

    assert reference.unit_mapping.loc[
        2, "unit_mapping_status"
    ] == "manual_override"


def test_reject_missing_reference_file(reference_directory):
    path = reference_directory / "unit_mapping.csv"
    path.unlink()

    with pytest.raises(FileNotFoundError):
        load_reference_data(reference_directory)


def test_reject_invalid_reference_columns(reference_directory):
    path = reference_directory / "product_catalog.csv"

    df = pd.read_csv(path, **READ_OPTIONS)
    df = df.drop(columns=["product_family"])

    write_csv(df, path)

    with pytest.raises(ValueError, match="Unexpected reference columns"):
        load_reference_data(reference_directory)


def test_reject_duplicate_mapping_keys(reference_directory):
    path = reference_directory / "product_mapping.csv"

    df = pd.read_csv(path, **READ_OPTIONS)

    df = pd.concat(
        [df, df.iloc[[0]]],
        ignore_index=True,
    )

    write_csv(df, path)

    with pytest.raises(ValueError, match="Duplicate mapping keys"):
        load_reference_data(reference_directory)


def test_reject_inconsistent_mapping_keys(reference_directory):
    path = reference_directory / "origin_mapping.csv"

    df = pd.read_csv(path, **READ_OPTIONS)

    # Empty text must not be treated as NULL.
    df.loc[0, "category_raw"] = ""

    write_csv(df, path)

    with pytest.raises(
        ValueError,
        match="Product and origin mapping keys do not match",
    ):
        load_reference_data(reference_directory)


@pytest.mark.parametrize(
    "filename,row,column,value,error_message",
    [
        (
            "product_catalog.csv",
            0,
            "canonical_product_code",
            "",
            "Missing catalog attribute",
        ),
        (
            "product_mapping.csv",
            0,
            "canonical_product_code",
            "invalid_product",
            "Unknown canonical product codes",
        ),
        (
            "product_mapping.csv",
            1,
            "requires_manual_review",
            "False",
            "Missing required manual review flag",
        ),
        (
            "product_mapping.csv",
            3,
            "canonical_product_code",
            "apple",
            "Unexpected code for unmapped product",
        ),
        (
            "unit_mapping.csv",
            0,
            "quantity_in_standard_unit",
            "-5",
            "Quantity must be finite and positive",
        ),
        (
            "unit_mapping.csv",
            0,
            "price_basis_quantity",
            "2",
            "Inconsistent mapped price basis",
        ),
        (
            "unit_mapping.csv",
            1,
            "price_basis_quantity",
            "1",
            "Invalid conditional price basis",
        ),
        (
            "unit_mapping.csv",
            2,
            "price_basis_quantity",
            "2",
            "Invalid manual override price basis",
        ),
        (
            "origin_mapping.csv",
            0,
            "country_code",
            pd.NA,
            "Domestic product must have PL country code",
        ),
        (
            "origin_mapping.csv",
            1,
            "country_code",
            "PL",
            "Unexpected country code for uncertain origin",
        ),
    ],
)
def test_reject_invalid_reference_values(
    reference_directory,
    filename,
    row,
    column,
    value,
    error_message,
):
    path = reference_directory / filename

    df = pd.read_csv(path, **READ_OPTIONS)
    df.loc[row, column] = value

    write_csv(df, path)

    with pytest.raises(ValueError, match=error_message):
        load_reference_data(reference_directory)