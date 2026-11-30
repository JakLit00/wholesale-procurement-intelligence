import pandas as pd

from wholesale_procurement.standardization.reference_data import (
    MAPPING_KEY,
    ReferenceData,
)

INFORMATION_ROW_PATTERN = (
    r"(?:Owoce suszone\s+informacja\s+pod nr tel\."
    r"|Ryby\s+inf\.\s+pod tel\.)"
    r"\s*[0-9]{3}\s*[0-9]{3}\s*[0-9]{3}"
)


def identify_information_rows(df: pd.DataFrame) -> pd.Series:
    # Missing prices alone do not make a row informational; require the full known shape.
    return (
        df["market_code"].eq("targpiast")
        & df["category_raw"].isna()
        & df["origin_raw"].isna()
        & df["product_name_raw"].str.fullmatch(
            INFORMATION_ROW_PATTERN,
            case=False,
            na=False,
        )
        & df["packaging_raw"].eq("-")
        & df["price_range_raw"].eq("-")
        & df["min_price_raw"].isna()
        & df["max_price_raw"].isna()
    ).fillna(False)


def map_products(
    records: pd.DataFrame,
    reference: ReferenceData,
) -> pd.DataFrame:
    result = records.merge(
        reference.product_mapping,
        on=MAPPING_KEY,
        how="left",
        validate="many_to_one",
        indicator="_product_match",
        sort=False,
    )

    unmatched = result["_product_match"].eq("left_only")
    # Explicit reference mappings take precedence over the fallback scope rule.
    information_rows = unmatched & identify_information_rows(result)

    result["mapping_source"] = pd.Series(
        "reference",
        index=result.index,
        dtype="string",
    )

    result.loc[unmatched, "mapping_status"] = "unmapped"
    result.loc[unmatched, "mapping_confidence"] = "low"
    result.loc[unmatched, "requires_manual_review"] = "True"
    result.loc[unmatched, "mapping_source"] = "not_found"

    result.loc[information_rows, "mapping_status"] = "out_of_scope"
    result.loc[information_rows, "mapping_confidence"] = "high"
    result.loc[information_rows, "requires_manual_review"] = "False"
    result.loc[information_rows, "mapping_source"] = "scope_rule"

    result["requires_manual_review"] = (
        result["requires_manual_review"].eq("True").astype("boolean")
    )

    result = result.drop(columns="_product_match")

    result = result.merge(
        reference.product_catalog,
        on="canonical_product_code",
        how="left",
        validate="many_to_one",
        sort=False,
    )

    if len(result) != len(records):
        raise ValueError("Product mapping changed the source record count.")

    return result