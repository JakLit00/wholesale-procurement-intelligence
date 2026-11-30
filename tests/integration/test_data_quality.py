import json
from datetime import UTC, date, datetime
from decimal import Decimal

import pandas as pd
import pytest

from wholesale_procurement.quality.quarantine import (
    DataQualityError,
    run_data_quality,
)
from wholesale_procurement.quality.reporting import (
    build_quality_report,
)
from wholesale_procurement.quality.validation import (
    validate_standardized_records,
)


@pytest.fixture(autouse=True)
def disable_gx_analytics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GX_ANALYTICS_ENABLED", "False")


@pytest.fixture
def standardized_records() -> pd.DataFrame:
    valid: dict[str, object] = {
        "market_code": "zjazdowa",
        "source_url": "https://example.invalid/prices",
        "publication_id": "zjazdowa:2026-11-30",
        "publication_date": date(2026, 11, 30),
        "publication_time": None,
        "extracted_at": datetime(2026, 11, 30, tzinfo=UTC),
        "content_hash": "a" * 64,
        "category_raw": "Vegetables",
        "product_name_raw": "Potatoes",
        "origin_raw": None,
        "packaging_raw": "1 kg",
        "price_range_raw": None,
        "min_price_raw": "10",
        "max_price_raw": "30",
        "source_snapshot": "test_snapshot.html",
        "canonical_product_code": "potato",
        "mapping_status": "mapped",
        "mapping_confidence": "high",
        "requires_manual_review": False,
        "mapping_source": "reference",
        "canonical_product_name_pl": "Ziemniaki",
        "canonical_product_name_en": "Potatoes",
        "product_category": "vegetable",
        "product_family": "potato",
        "product_variety": None,
        "quoted_price_min_pln": Decimal("10"),
        "quoted_price_max_pln": Decimal("30"),
        "quoted_price_midpoint_pln": Decimal("20"),
        "price_kind": "range",
        "price_status": "valid",
        "price_issue": None,
        "standard_unit": "kg",
        "quantity_in_standard_unit": Decimal("1"),
        "price_basis_quantity": Decimal("1"),
        "price_basis": "quoted_quantity",
        "unit_mapping_status": "mapped",
        "unit_mapping_reason": None,
        "standard_price_min_pln": Decimal("10"),
        "standard_price_max_pln": Decimal("30"),
        "standard_price_midpoint_pln": Decimal("20"),
        "conversion_status": "converted",
        "origin_status": "domestic",
        "country_code": "PL",
        "origin_mapping_source": "reference",
    }

    # Missing and invalid prices retain metadata but no normalized price values.
    unavailable_prices = {
        "quoted_price_min_pln": None,
        "quoted_price_max_pln": None,
        "quoted_price_midpoint_pln": None,
        "standard_price_min_pln": None,
        "standard_price_max_pln": None,
        "standard_price_midpoint_pln": None,
        "price_kind": None,
        "conversion_status": "price_unavailable",
    }

    missing = valid | unavailable_prices | {
        "product_name_raw": "Unknown product",
        "min_price_raw": None,
        "max_price_raw": None,
        "price_status": "missing",
        "price_issue": "price_missing",
        "canonical_product_code": None,
        "canonical_product_name_pl": None,
        "canonical_product_name_en": None,
        "product_category": None,
        "product_family": None,
        "mapping_status": "unmapped",
        "mapping_confidence": "low",
        "mapping_source": "not_found",
        "requires_manual_review": True,
        "origin_status": "unknown",
        "country_code": None,
        "origin_mapping_source": "not_found",
        "standard_unit": None,
        "quantity_in_standard_unit": None,
        "price_basis_quantity": None,
        "price_basis": None,
        "unit_mapping_status": "not_found",
        "unit_mapping_reason": "Reference not found.",
    }

    invalid = valid | unavailable_prices | {
        "min_price_raw": "30",
        "max_price_raw": "10",
        "price_status": "invalid",
        "price_issue": "reversed_price_range",
    }

    excluded = missing | {
        "product_name_raw": "Information row",
        "packaging_raw": "-",
        "mapping_status": "out_of_scope",
        "mapping_confidence": "high",
        "mapping_source": "scope_rule",
        "requires_manual_review": False,
        "price_status": "out_of_scope",
        "price_issue": None,
        "unit_mapping_status": "out_of_scope",
        "unit_mapping_reason": None,
        "conversion_status": "out_of_scope",
        "origin_status": None,
        "origin_mapping_source": "scope_rule",
    }

    # Define the fixture independently of the suite's expected column list.
    return pd.DataFrame(
        [valid, missing, invalid, excluded]
    )


def test_quality_pipeline(
    standardized_records: pd.DataFrame,
) -> None:
    original = standardized_records.copy(deep=True)

    quality = run_data_quality(standardized_records)

    assert quality.validation_result.success
    assert (
        quality.validation_result.statistics[
            "evaluated_expectations"
        ] == 69
    )

    assert quality.accepted_records.index.tolist() == [0, 1]
    assert quality.quarantined_records.index.tolist() == [2]
    assert quality.excluded_records.index.tolist() == [3]

    combined = pd.concat(
        [
            quality.accepted_records,
            quality.quarantined_records,
            quality.excluded_records,
        ]
    ).sort_index()

    pd.testing.assert_frame_equal(
        combined,
        original,
    )

    pd.testing.assert_frame_equal(
        standardized_records,
        original,
    )

    report = build_quality_report(quality)

    assert report["record_counts"] == {
        "total": 4,
        "in_scope": 3,
        "accepted": 2,
        "quarantined": 1,
        "excluded": 1,
        "mapped": 2,
        "valid_prices": 1,
        "converted_prices": 1,
        "converted_with_override": 0,
        "known_country": 2,
        "requires_manual_review": 1,
    }

    assert report["quality_rates_pct"] == {
        "accepted_record_rate": 66.67,
        "product_mapping_rate": 66.67,
        "valid_price_rate": 33.33,
        "unit_conversion_rate": 100.0,
        "standard_price_availability": 33.33,
        "known_country_rate": 66.67,
        "manual_review_rate": 33.33,
    }

    assert report["quarantine_reasons"] == {
        "reversed_price_range": 1,
    }

    assert report["price_warnings"] == {
        "wide_price_ranges": 1,
        "price_outliers": 0,
        "warning_events": 1,
        "records_with_warnings": 1,
        "outlier_evaluated_records": 0,
        "outlier_not_evaluated_records": 1,
    }

    assert report["markets"] == {
        "zjazdowa": {
            "total": 4,
            "accepted": 2,
            "quarantined": 1,
            "excluded": 1,
        },
    }

    serialized = json.dumps(
        report,
        allow_nan=False,
    )

    assert json.loads(serialized) == report


def test_report_without_in_scope_records(
    standardized_records: pd.DataFrame,
) -> None:
    records = standardized_records.iloc[[3]].copy()

    quality = run_data_quality(records)
    report = build_quality_report(quality)

    assert quality.accepted_records.empty
    assert quality.quarantined_records.empty
    assert len(quality.excluded_records) == 1

    # Undefined quality rates must remain null rather than become zero.
    assert report["quality_rates_pct"] == {
        "accepted_record_rate": None,
        "product_mapping_rate": None,
        "valid_price_rate": None,
        "unit_conversion_rate": None,
        "standard_price_availability": None,
        "known_country_rate": None,
        "manual_review_rate": None,
    }


def test_repeated_single_record_validation(
    standardized_records: pd.DataFrame,
) -> None:
    for position in range(len(standardized_records)):
        records = standardized_records.iloc[
            [position]
        ].copy()

        validation = validate_standardized_records(records)

        assert validation.success
        assert (
            validation.statistics["evaluated_expectations"]
            == 69
        )


@pytest.mark.parametrize(
    ("row", "column", "value"),
    [
        (0, "market_code", "unsupported_market"),
        (0, "canonical_product_code", None),
        (0, "country_code", "DE"),
        (0, "quoted_price_min_pln", None),
        (0, "standard_price_midpoint_pln", Decimal("31")),
        (2, "price_issue", None),
    ],
)
def test_contract_violations_stop_processing(
    standardized_records: pd.DataFrame,
    row: int,
    column: str,
    value: str | Decimal | None,
) -> None:
    records = standardized_records.copy(deep=True)

    values = records[column].tolist()
    values[row] = value

    records[column] = pd.Series(
        values,
        index=records.index,
        dtype=records[column].dtype,
    )

    with pytest.raises(DataQualityError) as error:
        run_data_quality(records)

    assert not error.value.validation_result.success
    assert (
        error.value.validation_result.statistics[
            "unsuccessful_expectations"
        ] > 0
    )