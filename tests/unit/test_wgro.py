from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest
from bs4 import BeautifulSoup

from wholesale_procurement.extraction.wgro import (
    MARKET_CODE,
    SOURCE_URL,
    build_extracted_dataframe,
    calculate_content_hash,
    parse_product_rows,
    parse_publication_date,
)

FIXTURE_PATH = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "wgro_sample.html"
)

EXTRACTED_AT = datetime(2026, 11, 30, 14, 0, tzinfo=UTC)


@pytest.fixture
def sample_html() -> bytes:
    return FIXTURE_PATH.read_bytes()


def test_parse_publication_date(sample_html):
    assert parse_publication_date(sample_html) == date(2026, 11, 30)


def test_missing_publication_heading(sample_html):
    html = sample_html.replace(
        b'id="wdt-table-title-132"',
        b'id="unknown"',
    )

    with pytest.raises(ValueError, match="publication heading not found"):
        parse_publication_date(html)


def test_missing_publication_date(sample_html):
    html = sample_html.replace(b"30.11.2026", b"")

    with pytest.raises(ValueError, match="publication date not found"):
        parse_publication_date(html)


def test_invalid_publication_date(sample_html):
    html = sample_html.replace(b"30.11.2026", b"31.11.2026")

    with pytest.raises(ValueError):
        parse_publication_date(html)


def test_parse_product_rows(sample_html):
    records = parse_product_rows(sample_html)

    assert len(records) == 3

    assert records[0] == {
        "product_name_raw": "Bakłażany",
        "origin_raw": "kraj",
        "packaging_raw": "5 kg",
        "min_price_raw": "40.00",
        "max_price_raw": "45.00",
    }


def test_preserve_product_variants(sample_html):
    records = parse_product_rows(sample_html)

    broccoli = [
        record
        for record in records
        if record["product_name_raw"] == "Brokuły"
    ]

    assert len(broccoli) == 2

    assert {record["origin_raw"] for record in broccoli} == {
        "kraj",
        "import",
    }

    assert {record["packaging_raw"] for record in broccoli} == {
        "1 szt.",
        "10 szt.",
    }


def test_missing_price_table(sample_html):
    html = sample_html.replace(
        b'data-wpdatatable_id="132"',
        b'data-wpdatatable_id="999"',
    )

    with pytest.raises(ValueError, match="price table not found"):
        parse_product_rows(html)


def test_unexpected_table_headers(sample_html):
    html = sample_html.replace(
        b"<th>Gramatura</th>",
        b"<th>Unknown</th>",
    )

    with pytest.raises(ValueError, match="Unexpected WGRO table headers"):
        parse_product_rows(html)


def test_unexpected_number_of_columns(sample_html):
    html = sample_html.replace(b"<td>45.00</td>", b"", 1)

    with pytest.raises(ValueError, match="Unexpected number of columns"):
        parse_product_rows(html)


def test_empty_product_table(sample_html):
    soup = BeautifulSoup(sample_html, "html.parser")

    for row in soup.select("tbody tr"):
        row.decompose()

    with pytest.raises(ValueError, match="No WGRO product records found"):
        parse_product_rows(soup.encode())


def test_content_hash_ignores_unused_columns(sample_html):
    modified_html = sample_html.replace(
        b"<td>42.50</td>",
        b"<td>999.99</td>",
    ).replace(
        b"<td>0%</td>",
        b"<td>#REF!</td>",
    )

    original_records = parse_product_rows(sample_html)
    modified_records = parse_product_rows(modified_html)

    assert original_records == modified_records

    assert calculate_content_hash(original_records) == (
        calculate_content_hash(modified_records)
    )


def test_content_hash_ignores_record_order(sample_html):
    records = parse_product_rows(sample_html)

    assert calculate_content_hash(records) == calculate_content_hash(
        list(reversed(records))
    )


def test_content_hash_detects_price_change(sample_html):
    records = parse_product_rows(sample_html)

    modified_records = [record.copy() for record in records]
    modified_records[0]["min_price_raw"] = "41.00"

    assert calculate_content_hash(records) != calculate_content_hash(
        modified_records
    )


def test_build_extracted_dataframe(sample_html):
    df = build_extracted_dataframe(sample_html, EXTRACTED_AT)

    assert df.shape == (3, 12)

    assert list(df.columns) == [
        "market_code",
        "source_url",
        "publication_id",
        "publication_date",
        "extracted_at",
        "content_hash",
        "category_raw",
        "product_name_raw",
        "origin_raw",
        "packaging_raw",
        "min_price_raw",
        "max_price_raw",
    ]

    assert df["market_code"].eq(MARKET_CODE).all()
    assert df["source_url"].eq(SOURCE_URL).all()
    assert df["publication_id"].eq("wgro:2026-11-30").all()
    assert df["publication_date"].eq(date(2026, 11, 30)).all()
    assert df["extracted_at"].eq(pd.Timestamp(EXTRACTED_AT)).all()
    assert df["category_raw"].isna().all()
    assert df["content_hash"].nunique() == 1


def test_new_publication_date_with_unchanged_prices(sample_html):
    updated_html = sample_html.replace(b"30.11.2026", b"01.12.2026")

    first_df = build_extracted_dataframe(sample_html, EXTRACTED_AT)

    second_df = build_extracted_dataframe(
        updated_html,
        EXTRACTED_AT + timedelta(days=1),
    )

    assert first_df["publication_id"].iloc[0] != second_df["publication_id"].iloc[0]
    assert first_df["content_hash"].iloc[0] == second_df["content_hash"].iloc[0]


def test_reject_naive_extraction_timestamp(sample_html):
    naive_timestamp = datetime(2026, 11, 30, 14, 0)

    with pytest.raises(ValueError, match="timezone-aware"):
        build_extracted_dataframe(sample_html, naive_timestamp)