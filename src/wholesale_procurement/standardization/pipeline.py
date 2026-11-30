import pandas as pd

from wholesale_procurement.standardization.origin_standardization import (
    standardize_origins,
)
from wholesale_procurement.standardization.price_normalization import (
    normalize_prices,
)
from wholesale_procurement.standardization.product_mapping import (
    map_products,
)
from wholesale_procurement.standardization.reference_data import (
    ReferenceData,
)
from wholesale_procurement.standardization.source_records import (
    COMMON_COLUMNS,
)
from wholesale_procurement.standardization.unit_normalization import (
    normalize_units,
)


def standardize_records(
    records: pd.DataFrame,
    reference: ReferenceData,
) -> pd.DataFrame:
    if records.empty:
        raise ValueError("Source records are empty.")

    if records.columns.tolist() != COMMON_COLUMNS:
        raise ValueError("Invalid source record schema.")

    result = map_products(records, reference)
    result = normalize_prices(result)
    result = normalize_units(result, reference)
    result = standardize_origins(result, reference)

    if len(result) != len(records):
        raise ValueError("Standardization changed the source record count.")

    return result