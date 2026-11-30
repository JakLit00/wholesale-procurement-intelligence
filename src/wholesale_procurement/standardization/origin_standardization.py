import pandas as pd

from wholesale_procurement.standardization.reference_data import (
    MAPPING_KEY,
    ReferenceData,
)


def standardize_origins(
    records: pd.DataFrame,
    reference: ReferenceData,
) -> pd.DataFrame:
    required_columns = [
        *MAPPING_KEY,
        "mapping_status",
    ]

    missing_columns = set(required_columns) - set(records.columns)

    if missing_columns:
        raise ValueError(
            f"Missing origin standardization columns: {sorted(missing_columns)}"
        )

    result = records.merge(
        reference.origin_mapping,
        on=MAPPING_KEY,
        how="left",
        validate="many_to_one",
        indicator="_origin_match",
        sort=False,
    )

    unmatched = result["_origin_match"].eq("left_only")
    out_of_scope = result["mapping_status"].eq("out_of_scope")

    result["origin_mapping_source"] = pd.Series(
        "reference",
        index=result.index,
        dtype="string",
    )

    # Without an exact reference match, do not infer origin from the product name.
    result.loc[unmatched, "origin_status"] = "unknown"
    result.loc[unmatched, "country_code"] = pd.NA
    result.loc[unmatched, "origin_mapping_source"] = "not_found"

    result.loc[out_of_scope, "origin_status"] = pd.NA
    result.loc[out_of_scope, "country_code"] = pd.NA
    result.loc[out_of_scope, "origin_mapping_source"] = "scope_rule"

    result = result.drop(columns="_origin_match")

    for column in [
        "origin_status",
        "country_code",
        "origin_mapping_source",
    ]:
        result[column] = result[column].astype("string")

    if len(result) != len(records):
        raise ValueError(
            "Origin standardization changed the source record count."
        )

    return result