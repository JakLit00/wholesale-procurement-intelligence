import great_expectations as gx
import pandas as pd
from great_expectations.core.expectation_validation_result import (
    ExpectationSuiteValidationResult,
)

from wholesale_procurement.quality.expectation_suite import (
    build_expectation_suite,
)


def validate_standardized_records(
    records: pd.DataFrame,
) -> ExpectationSuiteValidationResult:
    # Each validation uses a fresh context to avoid persisting GX state between runs.
    context = gx.get_context(mode="ephemeral")

    data_source = context.data_sources.add_pandas(
        name="wholesale_pandas",
    )

    data_asset = data_source.add_dataframe_asset(
        name="standardized_records",
    )

    batch_definition = data_asset.add_batch_definition_whole_dataframe(
        "standardized_batch",
    )

    suite = context.suites.add(
        build_expectation_suite(),
    )

    validation_definition = gx.ValidationDefinition(
        name="standardized_records_validation",
        data=batch_definition,
        suite=suite,
    )

    validation_definition = context.validation_definitions.add(
        validation_definition,
    )

    return validation_definition.run(
        batch_parameters={"dataframe": records},
    )