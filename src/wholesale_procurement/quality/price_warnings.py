from decimal import Decimal
from statistics import median

import pandas as pd

from wholesale_procurement.standardization.reference_data import (
    MAPPING_KEY,
)

WIDE_PRICE_RATIO = Decimal("3")
MIN_OUTLIER_OBSERVATIONS = 12
MAD_SCALE = Decimal("1.4826")
OUTLIER_THRESHOLD = Decimal("6")


def detect_price_warnings(
    records: pd.DataFrame,
) -> pd.DataFrame:
    # Use positional indexes internally to support repeated source indexes.
    working = records.reset_index(drop=True)

    warnings = pd.DataFrame(
        {
            "price_wide": False,
            "price_outlier": False,
            "outlier_evaluated": False,
        },
        index=working.index,
    )

    valid = working.loc[
        working["price_status"].eq("valid")
    ]

    wide_mask = valid["quoted_price_max_pln"].ge(
        valid["quoted_price_min_pln"] * WIDE_PRICE_RATIO
    )

    warnings.loc[
        valid.index[wide_mask],
        "price_wide",
    ] = True

    # Compare identical source products without mixing markets or package sizes.
    groups = valid.groupby(
        list(MAPPING_KEY),
        dropna=False,
        sort=False,
    )

    for _, group in groups:
        if len(group) < MIN_OUTLIER_OBSERVATIONS:
            continue

        values = group["quoted_price_midpoint_pln"].tolist()
        center = median(values)

        deviations = [
            abs(value - center)
            for value in values
        ]

        mad = median(deviations)

        # A zero MAD cannot provide a meaningful normalized deviation.
        if mad == 0:
            continue

        limit = OUTLIER_THRESHOLD * MAD_SCALE * mad

        warnings.loc[
            group.index,
            "outlier_evaluated",
        ] = True

        outlier_indexes = [
            index
            for index, deviation in zip(
                group.index,
                deviations,
                strict=True,
            )
            if deviation > limit
        ]

        warnings.loc[
            outlier_indexes,
            "price_outlier",
        ] = True

    warnings.index = records.index

    return warnings


def summarize_price_warnings(
    records: pd.DataFrame,
) -> dict[str, int]:
    warnings = detect_price_warnings(records)

    valid_count = int(
        records["price_status"].eq("valid").sum()
    )

    evaluated_count = int(
        warnings["outlier_evaluated"].sum()
    )

    wide_count = int(
        warnings["price_wide"].sum()
    )

    outlier_count = int(
        warnings["price_outlier"].sum()
    )

    return {
        "wide_price_ranges": wide_count,
        "price_outliers": outlier_count,
        "warning_events": wide_count + outlier_count,
        "records_with_warnings": int(
            warnings[
                ["price_wide", "price_outlier"]
            ].any(axis=1).sum()
        ),
        "outlier_evaluated_records": evaluated_count,
        "outlier_not_evaluated_records": (
            valid_count - evaluated_count
        ),
    }