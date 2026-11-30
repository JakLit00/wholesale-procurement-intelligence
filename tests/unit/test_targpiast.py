from datetime import UTC, date, datetime, time, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest
from bs4 import BeautifulSoup

from wholesale_procurement.extraction.targpiast import (
    MARKET_CODE,
    SOURCE_URL,
    build_extracted_dataframe,
    calculate_content_hash,
    parse_product_rows,
    split_price_range,
    validate_publication,
)

FIXTURE_PATH = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "targpiast_sample.html"
)

EXTRACTED_AT = datetime(2026, 11, 30, 15, 0, tzinfo=UTC)
PUBLICATION_ID = "1411"
PUBLICATION_DATETIME = "2026-11-27 08:32:36"


@pytest.fixture
def sample_html() -> bytes:
    return FIXTURE_PATH.read_bytes()


@pytest.mark.parametrize(
    ("price", "expected"),
    [
        ("8,00-13,00", ("8,00", "13,00")),
        ("4,00 - 6,50", ("4,00", "6,50")),
        ("5,00–7,00", ("5,00", "7,00")),
        ("-", (None, None)),
        ("", (None, None)),
        ("5,00", (None, None)),
        ("brak", (None, None)),
        # Extraction preserves reversed bounds for the standardization stage to reject.
        ("15,00-10,00", ("15,00", "10,00")),
    ],
)
def test_split_price_range(price, expected):
    assert split_price_range(price) == expected


def test_validate_publication(sample_html):
    published_at = validate_publication(
        sample_html,
        PUBLICATION_ID,
        PUBLICATION_DATETIME,
    )

    assert published_at == datetime(2026, 11, 27, 8, 32, 36)


@pytest.mark.parametrize(
    ("publication_id", "publication_datetime", "error"),
    [
        (
            "abc",
            PUBLICATION_DATETIME,
            "Invalid Targpiast publication ID",
        ),
        (
            "9999",
            PUBLICATION_DATETIME,
            "Expected one option",
        ),
        (
            PUBLICATION_ID,
            "2026-11-28 08:32:36",
            "publication datetime mismatch",
        ),
        (
            PUBLICATION_ID,
            "invalid-date",
            "does not match format",
        ),
    ],
)
def test_invalid_publication_metadata(
    sample_html,
    publication_id,
    publication_datetime,
    error,
):
    with pytest.raises(ValueError, match=error):
        validate_publication(
            sample_html,
            publication_id,
            publication_datetime,
        )


def test_missing_publication_dropdown(sample_html):
    html = sample_html.replace(
        b'id="priceListDropDownList"',
        b'id="unknown"',
    )

    with pytest.raises(ValueError, match="publication dropdown not found"):
        validate_publication(
            html,
            PUBLICATION_ID,
            PUBLICATION_DATETIME,
        )


def test_duplicate_publication_id(sample_html):
    html = sample_html.replace(
        b"</select>",
        b'<option value="1411">2026-11-27 08:32:36</option></select>',
    )

    with pytest.raises(ValueError, match="Expected one option"):
        validate_publication(
            html,
            PUBLICATION_ID,
            PUBLICATION_DATETIME,
        )


def test_parse_product_rows(sample_html):
    records = parse_product_rows(sample_html)

    assert len(records) == 5

    assert records[0] == {
        "product_name_raw": "Ananasy",
        "packaging_raw": "szt.",
        "price_range_raw": "8,00-13,00",
    }

    assert records[2]["price_range_raw"] == "-"
    assert records[4]["packaging_raw"] == "0,5kg"


def test_missing_price_table(sample_html):
    html = sample_html.replace(
        b'class="table-responsive"',
        b'class="unknown"',
    )

    with pytest.raises(ValueError, match="Expected one Targpiast price table"):
        parse_product_rows(html)


def test_multiple_price_tables(sample_html):
    html = sample_html.replace(
        b"</body>",
        b'<div class="table-responsive"><table></table></div></body>',
    )

    with pytest.raises(ValueError, match="Expected one Targpiast price table"):
        parse_product_rows(html)


def test_unexpected_table_headers(sample_html):
    html = sample_html.replace(
        b"<th>Jednostka</th>",
        b"<th>Unknown</th>",
    )

    with pytest.raises(ValueError, match="Unexpected Targpiast table headers"):
        parse_product_rows(html)


def test_unexpected_number_of_columns(sample_html):
    soup = BeautifulSoup(sample_html, "html.parser")
    row = soup.select_one("tbody tr")

    assert row is not None

    row.find_all("td")[-1].decompose()

    with pytest.raises(ValueError, match="Unexpected number of columns"):
        parse_product_rows(soup.encode())


def test_empty_product_table(sample_html):
    soup = BeautifulSoup(sample_html, "html.parser")

    for row in soup.select("tbody tr"):
        row.decompose()

    with pytest.raises(ValueError, match="No Targpiast product records"):
        parse_product_rows(soup.encode())


def test_content_hash_ignores_record_order(sample_html):
    records = parse_product_rows(sample_html)

    assert calculate_content_hash(records) == calculate_content_hash(
        list(reversed(records))
    )


def test_content_hash_detects_price_change(sample_html):
    records = parse_product_rows(sample_html)

    modified_records = [record.copy() for record in records]
    modified_records[0]["price_range_raw"] = "9,00-13,00"

    assert calculate_content_hash(records) != calculate_content_hash(
        modified_records
    )


def test_content_hash_detects_duplicate_record(sample_html):
    records = parse_product_rows(sample_html)

    modified_records = records + [records[0].copy()]

    assert calculate_content_hash(records) != calculate_content_hash(
        modified_records
    )


def test_build_extracted_dataframe(sample_html):
    df = build_extracted_dataframe(
        sample_html,
        EXTRACTED_AT,
        PUBLICATION_ID,
        PUBLICATION_DATETIME,
    )

    assert df.shape == (5, 14)

    assert list(df.columns) == [
        "market_code",
        "source_url",
        "publication_id",
        "publication_date",
        "publication_time",
        "extracted_at",
        "content_hash",
        "category_raw",
        "product_name_raw",
        "origin_raw",
        "packaging_raw",
        "price_range_raw",
        "min_price_raw",
        "max_price_raw",
    ]

    assert df["market_code"].eq(MARKET_CODE).all()
    assert df["source_url"].eq(SOURCE_URL).all()
    assert df["publication_id"].eq("targpiast:1411").all()
    assert df["publication_date"].eq(date(2026, 11, 27)).all()
    assert df["publication_time"].tolist() == [time(8, 32, 36)] * len(df)
    assert df["extracted_at"].eq(pd.Timestamp(EXTRACTED_AT)).all()

    assert df["category_raw"].isna().all()
    assert df["origin_raw"].isna().all()

    assert df["min_price_raw"].isna().sum() == 2
    assert df["max_price_raw"].isna().sum() == 2

    assert df["min_price_raw"].iloc[0] == "8,00"
    assert df["max_price_raw"].iloc[0] == "13,00"
    assert df["content_hash"].nunique() == 1


def test_multiple_publications_on_same_day(sample_html):
    first_df = build_extracted_dataframe(
        sample_html,
        EXTRACTED_AT,
        "1409",
        "2026-11-18 08:00:00",
    )

    second_df = build_extracted_dataframe(
        sample_html,
        EXTRACTED_AT,
        "1410",
        "2026-11-18 10:30:14",
    )

    assert first_df["publication_date"].iloc[0] == (
        second_df["publication_date"].iloc[0]
    )

    assert first_df["publication_time"].iloc[0] != (
        second_df["publication_time"].iloc[0]
    )

    assert first_df["publication_id"].iloc[0] != (
        second_df["publication_id"].iloc[0]
    )

    assert first_df["content_hash"].iloc[0] == (
        second_df["content_hash"].iloc[0]
    )


def test_reject_naive_extraction_timestamp(sample_html):
    naive_timestamp = datetime(2026, 11, 30, 15, 0)

    with pytest.raises(ValueError, match="timezone-aware"):
        build_extracted_dataframe(
            sample_html,
            naive_timestamp,
            PUBLICATION_ID,
            PUBLICATION_DATETIME,
        )


def test_extraction_timestamp_converted_to_utc(sample_html):
    local_timestamp = datetime(
        2026,
        11,
        30,
        16,
        0,
        tzinfo=timezone(timedelta(hours=1)),
    )

    df = build_extracted_dataframe(
        sample_html,
        local_timestamp,
        PUBLICATION_ID,
        PUBLICATION_DATETIME,
    )

    assert df["extracted_at"].eq(pd.Timestamp(EXTRACTED_AT)).all()
    assert str(df["extracted_at"].dt.tz) == "UTC"