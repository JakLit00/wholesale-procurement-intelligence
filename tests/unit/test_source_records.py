from datetime import UTC, date, datetime, time, timedelta, timezone

import pandas as pd
import pytest

from wholesale_procurement.standardization.source_records import (
    COMMON_COLUMNS,
    align_source_records,
)

EXTRACTED_AT = datetime(2026, 11, 30, 15, 0, tzinfo=UTC)
CONTENT_HASH = "a" * 64
SOURCE_SNAPSHOT = "data/raw/example/snapshot.html"


def build_source_frame(market_code: str) -> pd.DataFrame:
    df = pd.DataFrame(
        {
            "market_code": [market_code, market_code],
            "source_url": ["https://example.com/prices"] * 2,
            "publication_id": [f"{market_code}:1"] * 2,
            "publication_date": [date(2026, 11, 30)] * 2,
            "extracted_at": [EXTRACTED_AT] * 2,
            "content_hash": [CONTENT_HASH] * 2,
            "product_name_raw": ["Jabłka", "Gruszka"],
            "packaging_raw": ["1,00 Kg", "250g"],
            "min_price_raw": ["2,50", pd.NA],
            "max_price_raw": ["4,00", pd.NA],
        }
    )

    if market_code in {"zjazdowa", "elizowka"}:
        df["category_raw"] = "Owoce"

    if market_code == "wgro":
        df["origin_raw"] = "kraj"

    if market_code == "targpiast":
        df["publication_time"] = pd.Series(
            [time(8, 30)] * len(df),
            index=df.index,
            dtype="object",
        )

        df["price_range_raw"] = ["2,50-4,00", "-"]

    return df


@pytest.mark.parametrize(
    "market_code",
    ["zjazdowa", "wgro", "elizowka", "targpiast"],
)
def test_align_source_records(market_code):
    source = build_source_frame(market_code)

    result = align_source_records(
        source,
        market_code,
        SOURCE_SNAPSHOT,
    )

    assert result.columns.tolist() == COMMON_COLUMNS
    assert result.shape == (2, 15)
    assert result["market_code"].eq(market_code).all()
    assert result["source_snapshot"].eq(SOURCE_SNAPSHOT).all()
    assert result["product_name_raw"].tolist() == ["Jabłka", "Gruszka"]


def test_preserve_missing_optional_columns():
    source = build_source_frame("zjazdowa")

    result = align_source_records(
        source,
        "zjazdowa",
        SOURCE_SNAPSHOT,
    )

    assert result["origin_raw"].isna().all()
    assert result["publication_time"].isna().all()
    assert result["price_range_raw"].isna().all()


def test_preserve_raw_values():
    source = build_source_frame("targpiast")

    source["product_name_raw"] = ["Gruszka  Konferencja", ""]
    source["packaging_raw"] = ["kg.", "-"]

    result = align_source_records(
        source,
        "targpiast",
        SOURCE_SNAPSHOT,
    )

    assert result["product_name_raw"].tolist() == [
        "Gruszka  Konferencja",
        "",
    ]

    assert result["packaging_raw"].tolist() == ["kg.", "-"]
    assert pd.isna(result["min_price_raw"].iloc[1])
    assert result["price_range_raw"].iloc[1] == "-"


def test_input_dataframe_is_not_modified():
    source = build_source_frame("zjazdowa")
    original = source.copy(deep=True)

    align_source_records(
        source,
        "zjazdowa",
        SOURCE_SNAPSHOT,
    )

    pd.testing.assert_frame_equal(source, original)


def test_convert_extraction_timestamp_to_utc():
    source = build_source_frame("wgro")

    local_timezone = timezone(timedelta(hours=1))

    source["extracted_at"] = EXTRACTED_AT.astimezone(
        local_timezone
    )

    result = align_source_records(
        source,
        "wgro",
        SOURCE_SNAPSHOT,
    )

    assert str(result["extracted_at"].dt.tz) == "UTC"
    assert result["extracted_at"].eq(EXTRACTED_AT).all()


def test_reject_empty_dataframe():
    source = build_source_frame("wgro").iloc[0:0]

    with pytest.raises(ValueError, match="DataFrame is empty"):
        align_source_records(
            source,
            "wgro",
            SOURCE_SNAPSHOT,
        )


def test_reject_missing_required_column():
    source = build_source_frame("wgro").drop(
        columns=["origin_raw"]
    )

    with pytest.raises(ValueError, match="origin_raw"):
        align_source_records(
            source,
            "wgro",
            SOURCE_SNAPSHOT,
        )


def test_reject_unexpected_column():
    source = build_source_frame("elizowka")
    source["unexpected"] = "value"

    with pytest.raises(ValueError, match="Unexpected source columns"):
        align_source_records(
            source,
            "elizowka",
            SOURCE_SNAPSHOT,
        )


def test_reject_inconsistent_publication_metadata():
    source = build_source_frame("zjazdowa")
    source["publication_id"] = [
        "zjazdowa:1",
        "zjazdowa:2",
    ]

    with pytest.raises(ValueError, match="Inconsistent publication metadata"):
        align_source_records(
            source,
            "zjazdowa",
            SOURCE_SNAPSHOT,
        )


def test_reject_invalid_content_hash():
    source = build_source_frame("targpiast")
    source["content_hash"] = "invalid"

    with pytest.raises(ValueError, match="Invalid content hash"):
        align_source_records(
            source,
            "targpiast",
            SOURCE_SNAPSHOT,
        )


def test_reject_naive_extraction_timestamp():
    source = build_source_frame("elizowka")
    source["extracted_at"] = EXTRACTED_AT.replace(tzinfo=None)

    with pytest.raises(ValueError, match="timezone-aware"):
        align_source_records(
            source,
            "elizowka",
            SOURCE_SNAPSHOT,
        )


def test_reject_missing_targpiast_publication_time():
    source = build_source_frame("targpiast")
    source["publication_time"] = pd.NA

    with pytest.raises(ValueError, match="Missing Targpiast publication time"):
        align_source_records(
            source,
            "targpiast",
            SOURCE_SNAPSHOT,
        )


def test_reject_non_string_raw_values():
    source = build_source_frame("wgro")
    source["min_price_raw"] = [2.50, 3.00]

    with pytest.raises(ValueError, match="Non-string raw values"):
        align_source_records(
            source,
            "wgro",
            SOURCE_SNAPSHOT,
        )


def test_reject_unsupported_market():
    source = build_source_frame("unknown")

    with pytest.raises(ValueError, match="Unsupported market"):
        align_source_records(
            source,
            "unknown",
            SOURCE_SNAPSHOT,
        )


def test_reject_market_mismatch():
    source = build_source_frame("zjazdowa")
    source["market_code"] = "elizowka"

    with pytest.raises(ValueError, match="Unexpected market code"):
        align_source_records(
            source,
            "zjazdowa",
            SOURCE_SNAPSHOT,
        )

@pytest.mark.parametrize(
    "market_code,column",
    [
        ("wgro", "category_raw"),
        ("elizowka", "origin_raw"),
        ("targpiast", "category_raw"),
        ("targpiast", "origin_raw"),
        ("targpiast", "min_price_raw"),
        ("targpiast", "max_price_raw"),
    ],
)
def test_preserve_all_null_string_column(market_code, column):
    source = build_source_frame(market_code)

    source[column] = pd.Series(
        pd.NA,
        index=source.index,
        dtype="string",
    )

    result = align_source_records(
        source,
        market_code,
        SOURCE_SNAPSHOT,
    )

    assert result[column].isna().all()
    assert str(result[column].dtype) == "string"
    assert len(result) == len(source)