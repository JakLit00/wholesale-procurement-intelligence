import re
from decimal import Decimal
from math import isnan
from typing import NamedTuple

import pandas as pd

PRICE_NUMBER = r"[+-]?[0-9]+(?:[.,][0-9]+)?"

PRICE_RANGE_PATTERN = re.compile(
    rf"({PRICE_NUMBER})\s*[-–—]\s*({PRICE_NUMBER})"
)

MISSING_PRICE_VALUES = {"", "-", "–", "—"}

PRICE_COLUMNS = [
    "quoted_price_min_pln",
    "quoted_price_max_pln",
    "quoted_price_midpoint_pln",
    "price_kind",
    "price_status",
    "price_issue",
]


class PriceResult(NamedTuple):
    minimum: Decimal | None
    maximum: Decimal | None
    midpoint: Decimal | None
    kind: str | None
    status: str
    issue: str | None


def is_missing_price(value: object) -> bool:
    if isinstance(value, str):
        return value.strip() in MISSING_PRICE_VALUES

    if value is None or value is pd.NA or value is pd.NaT:
        return True

    if isinstance(value, float):
        return isnan(value)

    return False


def parse_price_number(
    value: object,
    allow_currency: bool = False,
) -> Decimal:
    if not isinstance(value, str):
        raise ValueError("Invalid price value.")

    pattern = PRICE_NUMBER

    if allow_currency:
        pattern = rf"({PRICE_NUMBER})(?:\s*zł)?"
    else:
        pattern = rf"({PRICE_NUMBER})"

    match = re.fullmatch(pattern, value.strip())

    if match is None:
        raise ValueError("Invalid price format.")

    return Decimal(match.group(1).replace(",", "."))


def invalid_price(issue: str) -> PriceResult:
    return PriceResult(
        None,
        None,
        None,
        None,
        "invalid",
        issue,
    )


def missing_price() -> PriceResult:
    return PriceResult(
        None,
        None,
        None,
        None,
        "missing",
        "price_missing",
    )


def validate_price_range(
    minimum: Decimal,
    maximum: Decimal,
    kind: str,
) -> PriceResult:
    if minimum < 0 or maximum < 0:
        return invalid_price("negative_price")

    if minimum == 0 or maximum == 0:
        return invalid_price("zero_price")

    # Swapping the bounds would silently invent a correction to the source.
    if minimum > maximum:
        return invalid_price("reversed_price_range")

    # This reference midpoint is not a source-reported or transaction-weighted average.
    midpoint = (minimum + maximum) / Decimal("2")

    return PriceResult(
        minimum,
        maximum,
        midpoint,
        kind,
        "valid",
        None,
    )


def parse_targpiast_price(value: object) -> PriceResult:
    if is_missing_price(value):
        return missing_price()

    if not isinstance(value, str):
        return invalid_price("invalid_price_format")

    text = value.strip()
    range_match = PRICE_RANGE_PATTERN.fullmatch(text)

    if range_match is not None:
        minimum = parse_price_number(range_match.group(1))
        maximum = parse_price_number(range_match.group(2))

        return validate_price_range(
            minimum,
            maximum,
            "range",
        )

    try:
        price = parse_price_number(text)
    except ValueError:
        return invalid_price("invalid_price_format")

    return validate_price_range(
        price,
        price,
        "single",
    )


def parse_separate_prices(
    minimum_raw: object,
    maximum_raw: object,
    allow_currency: bool = False,
) -> PriceResult:
    minimum_missing = is_missing_price(minimum_raw)
    maximum_missing = is_missing_price(maximum_raw)

    if minimum_missing and maximum_missing:
        return missing_price()

    if minimum_missing or maximum_missing:
        return invalid_price("incomplete_price_range")

    try:
        minimum = parse_price_number(
            minimum_raw,
            allow_currency=allow_currency,
        )

        maximum = parse_price_number(
            maximum_raw,
            allow_currency=allow_currency,
        )
    except ValueError:
        return invalid_price("invalid_price_format")

    return validate_price_range(
        minimum,
        maximum,
        "range",
    )


def parse_source_price(
    market_code: str,
    price_range_raw: object,
    min_price_raw: object,
    max_price_raw: object,
    mapping_status: str,
) -> PriceResult:
    if mapping_status == "out_of_scope":
        return PriceResult(
            None,
            None,
            None,
            None,
            "out_of_scope",
            None,
        )

    # Extraction only splits ranges; the original cell also allows single-price quotes.
    if market_code == "targpiast":
        return parse_targpiast_price(price_range_raw)

    if market_code in {"zjazdowa", "wgro", "elizowka"}:
        return parse_separate_prices(
            min_price_raw,
            max_price_raw,
            allow_currency=market_code == "elizowka",
        )

    raise ValueError(f"Unsupported market: {market_code}")


def normalize_prices(records: pd.DataFrame) -> pd.DataFrame:
    required_columns = [
        "market_code",
        "price_range_raw",
        "min_price_raw",
        "max_price_raw",
        "mapping_status",
    ]

    missing_columns = set(required_columns) - set(records.columns)

    if missing_columns:
        raise ValueError(
            f"Missing price normalization columns: {sorted(missing_columns)}"
        )

    parsed_prices = [
        parse_source_price(
            market_code=market_code,
            price_range_raw=price_range_raw,
            min_price_raw=min_price_raw,
            max_price_raw=max_price_raw,
            mapping_status=mapping_status,
        )
        for (
            market_code,
            price_range_raw,
            min_price_raw,
            max_price_raw,
            mapping_status,
        ) in records[required_columns].itertuples(
            index=False,
            name=None,
        )
    ]

    prices = pd.DataFrame(
        parsed_prices,
        columns=PRICE_COLUMNS,
        index=records.index,
    )

    result = records.copy()

    for column in PRICE_COLUMNS[:3]:
        result[column] = prices[column].astype("object")

    for column in PRICE_COLUMNS[3:]:
        result[column] = prices[column].astype("string")

    return result