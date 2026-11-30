import great_expectations as gx
from great_expectations.expectations.core.expect_column_pair_values_a_to_be_greater_than_b import (
    ExpectColumnPairValuesAToBeGreaterThanB,
)
from great_expectations.expectations.core.expect_column_values_to_be_between import (
    ExpectColumnValuesToBeBetween,
)
from great_expectations.expectations.core.expect_column_values_to_be_in_set import (
    ExpectColumnValuesToBeInSet,
)
from great_expectations.expectations.core.expect_column_values_to_be_null import (
    ExpectColumnValuesToBeNull,
)
from great_expectations.expectations.core.expect_column_values_to_match_regex import (
    ExpectColumnValuesToMatchRegex,
)
from great_expectations.expectations.core.expect_column_values_to_not_be_null import (
    ExpectColumnValuesToNotBeNull,
)
from great_expectations.expectations.core.expect_table_columns_to_match_ordered_list import (
    ExpectTableColumnsToMatchOrderedList,
)
from great_expectations.expectations.core.expect_table_row_count_to_be_between import (
    ExpectTableRowCountToBeBetween,
)
from great_expectations.expectations.row_conditions import Column

from wholesale_procurement.standardization.reference_data import (
    STANDARD_UNITS,
    SUPPORTED_MARKETS,
)
from wholesale_procurement.standardization.source_records import (
    COMMON_COLUMNS,
)

STANDARDIZED_COLUMNS = [
    *COMMON_COLUMNS,
    "canonical_product_code",
    "mapping_status",
    "mapping_confidence",
    "requires_manual_review",
    "mapping_source",
    "canonical_product_name_pl",
    "canonical_product_name_en",
    "product_category",
    "product_family",
    "product_variety",
    "quoted_price_min_pln",
    "quoted_price_max_pln",
    "quoted_price_midpoint_pln",
    "price_kind",
    "price_status",
    "price_issue",
    "standard_unit",
    "quantity_in_standard_unit",
    "price_basis_quantity",
    "price_basis",
    "unit_mapping_status",
    "unit_mapping_reason",
    "standard_price_min_pln",
    "standard_price_max_pln",
    "standard_price_midpoint_pln",
    "conversion_status",
    "origin_status",
    "country_code",
    "origin_mapping_source",
]

REQUIRED_COLUMNS = [
    "market_code",
    "source_url",
    "publication_id",
    "publication_date",
    "extracted_at",
    "content_hash",
    "source_snapshot",
    "mapping_status",
    "mapping_confidence",
    "requires_manual_review",
    "mapping_source",
    "price_status",
    "unit_mapping_status",
    "conversion_status",
    "origin_mapping_source",
]

ALLOWED_VALUES = {
    "market_code": sorted(SUPPORTED_MARKETS),
    "mapping_status": [
        "mapped",
        "unmapped",
        "out_of_scope",
    ],
    "mapping_confidence": [
        "high",
        "medium",
        "low",
    ],
    "mapping_source": [
        "reference",
        "not_found",
        "scope_rule",
    ],
    "price_status": [
        "valid",
        "missing",
        "invalid",
        "out_of_scope",
    ],
    "price_kind": [
        "range",
        "single",
    ],
    "price_issue": [
        "price_missing",
        "invalid_price_format",
        "incomplete_price_range",
        "negative_price",
        "zero_price",
        "reversed_price_range",
    ],
    "standard_unit": sorted(STANDARD_UNITS),
    "price_basis": [
        "quoted_quantity",
        "unknown",
        "per_kg",
    ],
    "unit_mapping_status": [
        "mapped",
        "conditional",
        "manual_override",
        "not_found",
        "out_of_scope",
    ],
    "conversion_status": [
        "converted",
        "converted_with_override",
        "unit_unresolved",
        "price_unavailable",
        "out_of_scope",
    ],
    "origin_status": [
        "domestic",
        "imported",
        "unknown",
        "ambiguous",
    ],
    "origin_mapping_source": [
        "reference",
        "not_found",
        "scope_rule",
    ],
}

POSITIVE_VALUE_COLUMNS = [
    "quantity_in_standard_unit",
    "price_basis_quantity",
    "quoted_price_min_pln",
    "quoted_price_max_pln",
    "quoted_price_midpoint_pln",
    "standard_price_min_pln",
    "standard_price_max_pln",
    "standard_price_midpoint_pln",
]


def build_expectation_suite() -> gx.ExpectationSuite:
    suite = gx.ExpectationSuite(
        name="standardized_records"
    )

    suite.add_expectation(
        ExpectTableColumnsToMatchOrderedList(
            column_list=STANDARDIZED_COLUMNS,
        )
    )

    # Batch size varies between historical and incremental runs.
    suite.add_expectation(
        ExpectTableRowCountToBeBetween(
            min_value=1,
        )
    )

    # Optional business attributes may be missing, unlike metadata and statuses.
    for column in REQUIRED_COLUMNS:
        suite.add_expectation(
            ExpectColumnValuesToNotBeNull(
                column=column,
            )
        )

    for column, values in ALLOWED_VALUES.items():
        suite.add_expectation(
            ExpectColumnValuesToBeInSet(
                column=column,
                value_set=values,
            )
        )

    # Validate normalized values only; raw prices may contain source errors.
    for column in POSITIVE_VALUE_COLUMNS:
        suite.add_expectation(
            ExpectColumnValuesToBeBetween(
                column=column,
                min_value=0,
                strict_min=True,
            )
        )

    suite.add_expectation(
        ExpectColumnValuesToMatchRegex(
            column="content_hash",
            regex=r"^[a-f0-9]{64}$",
        )
    )

    suite.add_expectation(
        ExpectColumnValuesToMatchRegex(
            column="country_code",
            regex=r"^[A-Z]{2}$",
        )
    )

    # Missing price pairs are allowed, but partial or reversed pairs are not.
    for prefix in ("quoted_price", "standard_price"):
        suite.add_expectation(
            ExpectColumnPairValuesAToBeGreaterThanB(
                column_A=f"{prefix}_midpoint_pln",
                column_B=f"{prefix}_min_pln",
                or_equal=True,
                ignore_row_if="both_values_are_missing",
            )
        )

        suite.add_expectation(
            ExpectColumnPairValuesAToBeGreaterThanB(
                column_A=f"{prefix}_max_pln",
                column_B=f"{prefix}_midpoint_pln",
                or_equal=True,
                ignore_row_if="both_values_are_missing",
            )
        )
    # Price availability must agree with the normalization status.
    for column in (
        "quoted_price_min_pln",
        "quoted_price_max_pln",
        "quoted_price_midpoint_pln",
    ):
        suite.add_expectation(
            ExpectColumnValuesToNotBeNull(
                column=column,
                row_condition=Column("price_status") == "valid",
            )
        )

        suite.add_expectation(
            ExpectColumnValuesToBeNull(
                column=column,
                row_condition=Column("price_status") != "valid",
            )
        )

    converted_statuses = [
        "converted",
        "converted_with_override",
    ]

    for column in (
        "standard_price_min_pln",
        "standard_price_max_pln",
        "standard_price_midpoint_pln",
    ):
        suite.add_expectation(
            ExpectColumnValuesToNotBeNull(
                column=column,
                row_condition=Column("conversion_status").is_in(
                    converted_statuses
                ),
            )
        )

        suite.add_expectation(
            ExpectColumnValuesToBeNull(
                column=column,
                row_condition=Column("conversion_status").is_not_in(
                    converted_statuses
                ),
            )
        )

    suite.add_expectation(
        ExpectColumnValuesToNotBeNull(
            column="canonical_product_code",
            row_condition=Column("mapping_status") == "mapped",
        )
    )

    suite.add_expectation(
        ExpectColumnValuesToBeNull(
            column="canonical_product_code",
            row_condition=Column("mapping_status") != "mapped",
        )
    )

    suite.add_expectation(
        ExpectColumnValuesToNotBeNull(
            column="price_kind",
            row_condition=Column("price_status") == "valid",
        )
    )

    suite.add_expectation(
        ExpectColumnValuesToBeNull(
            column="price_kind",
            row_condition=Column("price_status") != "valid",
        )
    )

    suite.add_expectation(
        ExpectColumnValuesToNotBeNull(
            column="price_issue",
            row_condition=Column("price_status") == "invalid",
        )
    )

    # Informational rows have no business origin attributes.
    suite.add_expectation(
        ExpectColumnValuesToBeNull(
            column="origin_status",
            row_condition=Column("mapping_status") == "out_of_scope",
        )
    )

    suite.add_expectation(
        ExpectColumnValuesToNotBeNull(
            column="origin_status",
            row_condition=Column("mapping_status") != "out_of_scope",
        )
    )

    suite.add_expectation(
        ExpectColumnValuesToNotBeNull(
            column="country_code",
            row_condition=Column("origin_status") == "domestic",
        )
    )

    suite.add_expectation(
        ExpectColumnValuesToBeInSet(
            column="country_code",
            value_set=["PL"],
            row_condition=Column("origin_status") == "domestic",
        )
    )

    suite.add_expectation(
        ExpectColumnValuesToBeInSet(
            column="origin_status",
            value_set=["domestic"],
            row_condition=Column("country_code") == "PL",
        )
    )

    # Unknown origin must not be interpreted as domestic origin.
    suite.add_expectation(
        ExpectColumnValuesToBeNull(
            column="country_code",
            row_condition=(
                Column("origin_status").is_in(["unknown", "ambiguous"])
                | (Column("mapping_status") == "out_of_scope")
            ),
        )
    )

    for column in ("price_status", "conversion_status"):
        suite.add_expectation(
            ExpectColumnValuesToBeInSet(
                column=column,
                value_set=["out_of_scope"],
                row_condition=Column("mapping_status") == "out_of_scope",
            )
        )

    return suite