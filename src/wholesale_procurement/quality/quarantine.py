from dataclasses import dataclass

import pandas as pd
from great_expectations.core.expectation_validation_result import (
    ExpectationSuiteValidationResult,
)

from wholesale_procurement.quality.validation import (
    validate_standardized_records,
)


class DataQualityError(ValueError):
    def __init__(
        self,
        validation_result: ExpectationSuiteValidationResult,
    ) -> None:
        self.validation_result = validation_result

        failed_count = validation_result.statistics[
            "unsuccessful_expectations"
        ]

        super().__init__(
            f"Data quality validation failed: "
            f"{failed_count} unsuccessful expectations."
        )


@dataclass
class QualityResult:
    accepted_records: pd.DataFrame
    quarantined_records: pd.DataFrame
    excluded_records: pd.DataFrame
    validation_result: ExpectationSuiteValidationResult


def run_data_quality(
    records: pd.DataFrame,
) -> QualityResult:
    validation_result = validate_standardized_records(records)

    # Contract violations must stop processing before records are partitioned.
    if not validation_result.success:
        raise DataQualityError(validation_result)

    excluded = records["mapping_status"].eq("out_of_scope")

    quarantined = (
        ~excluded
        & records["price_status"].eq("invalid")
    )

    # Missing prices and unresolved mappings are retained as data limitations.
    accepted = ~(excluded | quarantined)

    accepted_records = records.loc[accepted].copy()
    quarantined_records = records.loc[quarantined].copy()
    excluded_records = records.loc[excluded].copy()

    partitioned_count = (
        len(accepted_records)
        + len(quarantined_records)
        + len(excluded_records)
    )

    if partitioned_count != len(records):
        raise ValueError(
            "Data quality partitioning changed the source record count."
        )

    return QualityResult(
        accepted_records=accepted_records,
        quarantined_records=quarantined_records,
        excluded_records=excluded_records,
        validation_result=validation_result,
    )