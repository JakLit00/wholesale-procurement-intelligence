from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pandas as pd

REFERENCE_DIRECTORY = Path("config/reference")

MAPPING_KEY = [
    "market_code",
    "category_raw",
    "product_name_raw",
    "origin_raw",
    "packaging_raw",
]

CATALOG_COLUMNS = [
    "canonical_product_code",
    "canonical_product_name_pl",
    "canonical_product_name_en",
    "product_category",
    "product_family",
    "product_variety",
]

PRODUCT_MAPPING_COLUMNS = [
    *MAPPING_KEY,
    "canonical_product_code",
    "mapping_status",
    "mapping_confidence",
    "requires_manual_review",
]

UNIT_MAPPING_COLUMNS = [
    *MAPPING_KEY,
    "standard_unit",
    "quantity_in_standard_unit",
    "price_basis_quantity",
    "price_basis",
    "unit_mapping_status",
    "unit_mapping_reason",
]

ORIGIN_MAPPING_COLUMNS = [
    *MAPPING_KEY,
    "origin_status",
    "country_code",
]

SUPPORTED_MARKETS = {
    "zjazdowa",
    "wgro",
    "elizowka",
    "targpiast",
}

STANDARD_UNITS = {
    "kg",
    "l",
    "piece",
    "bunch",
    "head",
    "cob",
}


@dataclass(frozen=True)
class ReferenceData:
    product_catalog: pd.DataFrame
    product_mapping: pd.DataFrame
    unit_mapping: pd.DataFrame
    origin_mapping: pd.DataFrame


def read_reference_csv(
    path: Path,
    expected_columns: list[str],
) -> pd.DataFrame:
    # Empty strings and source markers must remain distinct from the explicit NULL token.
    df = pd.read_csv(
        path,
        dtype="string",
        encoding="utf-8-sig",
        keep_default_na=False,
        na_values=[r"\N"],
    )

    if df.columns.tolist() != expected_columns:
        raise ValueError(f"Unexpected reference columns: {path.name}")

    if df.empty:
        raise ValueError(f"Empty reference file: {path.name}")

    return df


def validate_mapping_keys(
    df: pd.DataFrame,
    mapping_name: str,
) -> None:
    if df.duplicated(subset=MAPPING_KEY).any():
        raise ValueError(f"Duplicate mapping keys: {mapping_name}")

    if not df["market_code"].isin(SUPPORTED_MARKETS).all():
        raise ValueError(f"Unsupported market: {mapping_name}")

    if df["product_name_raw"].fillna("").str.strip().eq("").any():
        raise ValueError(f"Missing product name: {mapping_name}")


def get_mapping_keys(
    df: pd.DataFrame,
) -> set[tuple[str | None, ...]]:
    return {
        tuple(None if pd.isna(value) else value for value in row)
        for row in df[MAPPING_KEY].itertuples(
            index=False,
            name=None,
        )
    }


def validate_product_catalog(catalog: pd.DataFrame) -> None:
    required_columns = [
        "canonical_product_code",
        "canonical_product_name_pl",
        "canonical_product_name_en",
        "product_category",
        "product_family",
    ]

    for column in required_columns:
        if catalog[column].fillna("").str.strip().eq("").any():
            raise ValueError(f"Missing catalog attribute: {column}")

    if catalog["canonical_product_code"].duplicated().any():
        raise ValueError("Duplicate canonical product codes.")


def validate_product_mapping(
    mapping: pd.DataFrame,
    catalog: pd.DataFrame,
) -> None:
    validate_mapping_keys(mapping, "product_mapping")

    if not mapping["mapping_status"].isin(
        ["mapped", "unmapped"]
    ).all():
        raise ValueError("Invalid product mapping status.")

    if not mapping["mapping_confidence"].isin(
        ["high", "medium", "low"]
    ).all():
        raise ValueError("Invalid mapping confidence.")

    if not mapping["requires_manual_review"].isin(
        ["True", "False"]
    ).all():
        raise ValueError("Invalid manual review flag.")

    mapped = mapping["mapping_status"].eq("mapped")

    if mapping.loc[
        mapped, "canonical_product_code"
    ].fillna("").str.strip().eq("").any():
        raise ValueError("Missing canonical code for mapped product.")

    if mapping.loc[
        ~mapped, "canonical_product_code"
    ].notna().any():
        raise ValueError("Unexpected code for unmapped product.")

    unknown_codes = (
        set(mapping["canonical_product_code"].dropna())
        - set(catalog["canonical_product_code"])
    )

    if unknown_codes:
        raise ValueError("Unknown canonical product codes.")

    requires_review = (
        ~mapped
        | mapping["mapping_confidence"].isin(["medium", "low"])
    )

    if not mapping.loc[
        requires_review, "requires_manual_review"
    ].eq("True").all():
        raise ValueError("Missing required manual review flag.")


def parse_positive_quantity(value: object) -> Decimal:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Missing or invalid quantity.")

    try:
        quantity = Decimal(value)
    except InvalidOperation as error:
        raise ValueError("Invalid quantity format.") from error

    if not quantity.is_finite() or quantity <= 0:
        raise ValueError("Quantity must be finite and positive.")

    return quantity


def validate_unit_mapping(mapping: pd.DataFrame) -> None:
    validate_mapping_keys(mapping, "unit_mapping")

    if not mapping["standard_unit"].isin(STANDARD_UNITS).all():
        raise ValueError("Invalid standard unit.")

    if not mapping["unit_mapping_status"].isin(
        ["mapped", "conditional", "manual_override"]
    ).all():
        raise ValueError("Invalid unit mapping status.")

    if not mapping["price_basis"].isin(
        ["quoted_quantity", "unknown", "per_kg"]
    ).all():
        raise ValueError("Invalid price basis.")

    columns = [
        "unit_mapping_status",
        "standard_unit",
        "quantity_in_standard_unit",
        "price_basis_quantity",
        "price_basis",
        "unit_mapping_reason",
    ]

    for (
        status,
        unit,
        package_quantity_raw,
        basis_quantity_raw,
        price_basis,
        reason,
    ) in mapping[columns].itertuples(index=False, name=None):
        package_quantity = parse_positive_quantity(
            package_quantity_raw
        )

        # A known package size does not establish the quantity to which the price applies.
        if status == "conditional":
            if (
                pd.notna(basis_quantity_raw)
                or price_basis != "unknown"
            ):
                raise ValueError("Invalid conditional price basis.")

            if not isinstance(reason, str) or not reason.strip():
                raise ValueError("Missing conditional mapping reason.")

            continue

        basis_quantity = parse_positive_quantity(
            basis_quantity_raw
        )

        if status == "mapped":
            if (
                price_basis != "quoted_quantity"
                or basis_quantity != package_quantity
            ):
                raise ValueError("Inconsistent mapped price basis.")

        # An override changes the price basis while preserving the stated package size.
        if status == "manual_override":
            if (
                price_basis != "per_kg"
                or unit != "kg"
                or basis_quantity != Decimal("1")
            ):
                raise ValueError("Invalid manual override price basis.")

            if not isinstance(reason, str) or not reason.strip():
                raise ValueError("Missing manual override reason.")


def validate_origin_mapping(mapping: pd.DataFrame) -> None:
    validate_mapping_keys(mapping, "origin_mapping")

    if not mapping["origin_status"].isin(
        ["domestic", "imported", "unknown", "ambiguous"]
    ).all():
        raise ValueError("Invalid origin status.")

    country_codes = mapping["country_code"].dropna()

    if not all(country_codes.str.fullmatch(r"[A-Z]{2}")):
        raise ValueError("Invalid country code format.")

    domestic = mapping["origin_status"].eq("domestic")
    imported = mapping["origin_status"].eq("imported")

    uncertain = mapping["origin_status"].isin(
        ["unknown", "ambiguous"]
    )

    if not mapping.loc[
        domestic, "country_code"
    ].fillna("").eq("PL").all():
        raise ValueError("Domestic product must have PL country code.")

    if mapping.loc[
        imported, "country_code"
    ].fillna("").eq("PL").any():
        raise ValueError("Imported product cannot have PL country code.")

    if mapping.loc[uncertain, "country_code"].notna().any():
        raise ValueError("Unexpected country code for uncertain origin.")


def validate_reference_data(reference: ReferenceData) -> None:
    validate_product_catalog(reference.product_catalog)

    validate_product_mapping(
        reference.product_mapping,
        reference.product_catalog,
    )

    validate_unit_mapping(reference.unit_mapping)
    validate_origin_mapping(reference.origin_mapping)

    product_keys = get_mapping_keys(reference.product_mapping)
    unit_keys = get_mapping_keys(reference.unit_mapping)
    origin_keys = get_mapping_keys(reference.origin_mapping)

    if product_keys != unit_keys:
        raise ValueError("Product and unit mapping keys do not match.")

    if product_keys != origin_keys:
        raise ValueError("Product and origin mapping keys do not match.")


def load_reference_data(
    directory: Path = REFERENCE_DIRECTORY,
) -> ReferenceData:
    reference = ReferenceData(
        product_catalog=read_reference_csv(
            directory / "product_catalog.csv",
            CATALOG_COLUMNS,
        ),
        product_mapping=read_reference_csv(
            directory / "product_mapping.csv",
            PRODUCT_MAPPING_COLUMNS,
        ),
        unit_mapping=read_reference_csv(
            directory / "unit_mapping.csv",
            UNIT_MAPPING_COLUMNS,
        ),
        origin_mapping=read_reference_csv(
            directory / "origin_mapping.csv",
            ORIGIN_MAPPING_COLUMNS,
        ),
    )

    validate_reference_data(reference)

    return reference