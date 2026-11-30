from decimal import Decimal, localcontext

import pandas as pd

from wholesale_procurement.standardization.reference_data import (
    MAPPING_KEY,
    ReferenceData,
    parse_positive_quantity,
)

CONVERTIBLE_UNIT_STATUSES = {
    "mapped",
    "manual_override",
}

PRICE_COLUMNS = [
    "quoted_price_min_pln",
    "quoted_price_max_pln",
    "quoted_price_midpoint_pln",
]

STANDARD_PRICE_COLUMNS = [
    "standard_price_min_pln",
    "standard_price_max_pln",
    "standard_price_midpoint_pln",
]


def convert_price(
    price: object,
    quantity: Decimal,
) -> Decimal:
    if not isinstance(price, Decimal):
        raise ValueError("Expected a decimal price.")

    if not price.is_finite() or price <= 0:
        raise ValueError("Expected a finite and positive price.")

    with localcontext() as context:
        context.prec = 28
        return price / quantity


def normalize_units(
    records: pd.DataFrame,
    reference: ReferenceData,
) -> pd.DataFrame:
    required_columns = [
        *MAPPING_KEY,
        *PRICE_COLUMNS,
        "mapping_status",
        "price_status",
    ]

    missing_columns = set(required_columns) - set(records.columns)

    if missing_columns:
        raise ValueError(
            f"Missing unit normalization columns: {sorted(missing_columns)}"
        )

    result = records.merge(
        reference.unit_mapping,
        on=MAPPING_KEY,
        how="left",
        validate="many_to_one",
        indicator="_unit_match",
        sort=False,
    )

    unmatched = result["_unit_match"].eq("left_only")
    out_of_scope = result["mapping_status"].eq("out_of_scope")

    result.loc[
        unmatched, "unit_mapping_status"
    ] = "not_found"

    result.loc[
        unmatched, "unit_mapping_reason"
    ] = "Source combination not found in unit reference data."

    result.loc[
        out_of_scope, "unit_mapping_status"
    ] = "out_of_scope"

    result.loc[
        out_of_scope, "unit_mapping_reason"
    ] = pd.NA

    result = result.drop(columns="_unit_match")

    package_quantities = []
    basis_quantities = []
    standard_prices = []
    conversion_statuses = []

    columns = [
        "unit_mapping_status",
        "quantity_in_standard_unit",
        "price_basis_quantity",
        "price_status",
        *PRICE_COLUMNS,
    ]

    for (
        unit_status,
        package_raw,
        basis_raw,
        price_status,
        minimum,
        maximum,
        midpoint,
    ) in result[columns].itertuples(index=False, name=None):
        package_quantity = None
        basis_quantity = None

        if unit_status in {
            "mapped",
            "conditional",
            "manual_override",
        }:
            package_quantity = parse_positive_quantity(
                package_raw
            )

        if unit_status in CONVERTIBLE_UNIT_STATUSES:
            basis_quantity = parse_positive_quantity(
                basis_raw
            )

        package_quantities.append(package_quantity)
        basis_quantities.append(basis_quantity)

        if unit_status == "out_of_scope":
            conversion_status = "out_of_scope"
        elif price_status != "valid":
            conversion_status = "price_unavailable"
        elif basis_quantity is None:
            conversion_status = "unit_unresolved"
        else:
            # Use the quoted price basis, which may differ from the package size.
            standard_prices.append(
                (
                    convert_price(minimum, basis_quantity),
                    convert_price(maximum, basis_quantity),
                    convert_price(midpoint, basis_quantity),
                )
            )

            if unit_status == "manual_override":
                conversion_status = "converted_with_override"
            else:
                conversion_status = "converted"

            conversion_statuses.append(conversion_status)
            continue

        standard_prices.append((None, None, None))
        conversion_statuses.append(conversion_status)

    result["quantity_in_standard_unit"] = pd.Series(
        package_quantities,
        index=result.index,
        dtype="object",
    )

    result["price_basis_quantity"] = pd.Series(
        basis_quantities,
        index=result.index,
        dtype="object",
    )

    prices = pd.DataFrame(
        standard_prices,
        columns=STANDARD_PRICE_COLUMNS,
        index=result.index,
        dtype="object",
    )

    for column in STANDARD_PRICE_COLUMNS:
        result[column] = prices[column]

    result["conversion_status"] = pd.Series(
        conversion_statuses,
        index=result.index,
        dtype="string",
    )

    if len(result) != len(records):
        raise ValueError(
            "Unit normalization changed the source record count."
        )

    return result