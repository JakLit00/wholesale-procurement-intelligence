import pandas as pd
from great_expectations.core.expectation_validation_result import (
    ExpectationSuiteValidationResult,
)

from wholesale_procurement.quality.price_warnings import (
    summarize_price_warnings,
)
from wholesale_procurement.quality.quarantine import (
    QualityResult,
)


def calculate_percentage(
    numerator: int,
    denominator: int,
) -> float | None:
    if denominator == 0:
        return None

    return round(numerator / denominator * 100, 2)


def count_values(series: pd.Series) -> dict[str, int]:
    return {
        str(value): int(count)
        for value, count in series.value_counts().items()
    }


def summarize_validation(
    validation: ExpectationSuiteValidationResult,
) -> dict[str, object]:
    statistics = validation.statistics

    return {
        "success": bool(validation.success),
        "evaluated_expectations": int(
            statistics["evaluated_expectations"]
        ),
        "successful_expectations": int(
            statistics["successful_expectations"]
        ),
        "unsuccessful_expectations": int(
            statistics["unsuccessful_expectations"]
        ),
        "success_percent": float(
            statistics["success_percent"]
        ),
    }


def build_market_summary(
    quality: QualityResult,
) -> dict[str, dict[str, int]]:
    accepted = count_values(
        quality.accepted_records["market_code"]
    )

    quarantined = count_values(
        quality.quarantined_records["market_code"]
    )

    excluded = count_values(
        quality.excluded_records["market_code"]
    )

    markets = sorted(
        set(accepted) | set(quarantined) | set(excluded)
    )

    summary = {}

    for market in markets:
        accepted_count = accepted.get(market, 0)
        quarantined_count = quarantined.get(market, 0)
        excluded_count = excluded.get(market, 0)

        summary[market] = {
            "total": (
                accepted_count
                + quarantined_count
                + excluded_count
            ),
            "accepted": accepted_count,
            "quarantined": quarantined_count,
            "excluded": excluded_count,
        }

    return summary


def build_quality_report(
    quality: QualityResult,
) -> dict[str, object]:
    accepted_count = len(quality.accepted_records)
    quarantined_count = len(quality.quarantined_records)
    excluded_count = len(quality.excluded_records)

    in_scope_count = accepted_count + quarantined_count
    total_count = in_scope_count + excluded_count

    # Quality rates include rejected product observations, but not informational rows.
    in_scope = pd.concat(
        [
            quality.accepted_records,
            quality.quarantined_records,
        ],
        ignore_index=True,
    )

    mapped_count = int(
        in_scope["mapping_status"].eq("mapped").sum()
    )

    valid_price_count = int(
        in_scope["price_status"].eq("valid").sum()
    )

    converted_count = int(
        in_scope["conversion_status"].isin(
            ["converted", "converted_with_override"]
        ).sum()
    )

    override_count = int(
        in_scope["conversion_status"]
        .eq("converted_with_override")
        .sum()
    )

    known_country_count = int(
        in_scope["country_code"].notna().sum()
    )

    manual_review_count = int(
        in_scope["requires_manual_review"].sum()
    )

    return {
        "validation": summarize_validation(
            quality.validation_result
        ),
        "record_counts": {
            "total": total_count,
            "in_scope": in_scope_count,
            "accepted": accepted_count,
            "quarantined": quarantined_count,
            "excluded": excluded_count,
            "mapped": mapped_count,
            "valid_prices": valid_price_count,
            "converted_prices": converted_count,
            "converted_with_override": override_count,
            "known_country": known_country_count,
            "requires_manual_review": manual_review_count,
        },
        "quality_rates_pct": {
            "accepted_record_rate": calculate_percentage(
                accepted_count,
                in_scope_count,
            ),
            "product_mapping_rate": calculate_percentage(
                mapped_count,
                in_scope_count,
            ),
            "valid_price_rate": calculate_percentage(
                valid_price_count,
                in_scope_count,
            ),
            "unit_conversion_rate": calculate_percentage(
                converted_count,
                valid_price_count,
            ),
            "standard_price_availability": calculate_percentage(
                converted_count,
                in_scope_count,
            ),
            "known_country_rate": calculate_percentage(
                known_country_count,
                in_scope_count,
            ),
            "manual_review_rate": calculate_percentage(
                manual_review_count,
                in_scope_count,
            ),
        },
        "quarantine_reasons": count_values(
            quality.quarantined_records["price_issue"]
        ),
        "mapping_statuses": count_values(
            in_scope["mapping_status"]
        ),
        "price_statuses": count_values(
            in_scope["price_status"]
        ),
        "conversion_statuses": count_values(
            in_scope["conversion_status"]
        ),
        "origin_statuses": count_values(
            in_scope["origin_status"]
        ),
        "price_warnings": summarize_price_warnings(in_scope),
        "markets": build_market_summary(quality),
    }