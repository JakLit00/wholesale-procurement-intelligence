from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest
from bs4 import BeautifulSoup

from wholesale_procurement.extraction.elizowka import (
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
    / "elizowka_sample.html"
)

EXTRACTED_AT = datetime(2026, 11, 30, 14, 30, tzinfo=UTC)


@pytest.fixture
def sample_html() -> bytes:
    return FIXTURE_PATH.read_bytes()


def test_parse_publication_date(sample_html):
    assert parse_publication_date(sample_html) == date(2026, 11, 24)


def test_missing_publication_date(sample_html):
    html = sample_html.replace(b"24 listopada 2026", b"")

    with pytest.raises(ValueError, match="publication date not found"):
        parse_publication_date(html)


def test_invalid_publication_date(sample_html):
    html = sample_html.replace(
        b"24 listopada 2026",
        b"31 listopada 2026",
    )

    with pytest.raises(ValueError):
        parse_publication_date(html)


def test_unknown_month(sample_html):
    html = sample_html.replace(b"listopada", b"unknown")

    with pytest.raises(ValueError, match="Unknown Polish month"):
        parse_publication_date(html)


def test_parse_product_rows(sample_html):
    records = parse_product_rows(sample_html)

    assert len(records) == 5

    assert records[0] == {
        "category_raw": "Grzyby",
        "product_name_raw": "boczniak",
        "packaging_raw": "kg",
        "min_price_raw": "21.00 zł",
        "max_price_raw": "23.50 zł",
    }

    assert len({record["category_raw"] for record in records}) == 4

    product_names = {
        record["product_name_raw"] for record in records
    }

    assert "bazylia - zioła świeże" in product_names
    assert "boczek b/k" in product_names


def test_missing_category(sample_html):
    soup = BeautifulSoup(sample_html, "html.parser")
    soup.select("div.notowania_cat")[-1].decompose()

    with pytest.raises(ValueError, match="Unexpected Elizowka categories"):
        parse_product_rows(soup.encode())


def test_duplicate_category(sample_html):
    soup = BeautifulSoup(sample_html, "html.parser")
    headings = soup.select("span.notowania_header")
    headings[-1].string = "Grzyby"

    with pytest.raises(ValueError, match="Duplicate Elizowka category"):
        parse_product_rows(soup.encode())


def test_missing_category_table(sample_html):
    soup = BeautifulSoup(sample_html, "html.parser")
    table = soup.select_one("table.elizowka_table")

    assert table is not None

    table.decompose()

    with pytest.raises(ValueError, match="Missing Elizowka table"):
        parse_product_rows(soup.encode())


def test_unexpected_table_headers(sample_html):
    html = sample_html.replace(
        b"<th>jm.</th>",
        b"<th>Unknown</th>",
        1,
    )

    with pytest.raises(ValueError, match="Unexpected table headers"):
        parse_product_rows(html)


def test_unexpected_number_of_columns(sample_html):
    soup = BeautifulSoup(sample_html, "html.parser")
    row = soup.select_one("tbody tr")

    assert row is not None

    row.find_all("td")[-1].decompose()

    with pytest.raises(ValueError, match="Unexpected number of columns"):
        parse_product_rows(soup.encode())


def test_empty_category(sample_html):
    soup = BeautifulSoup(sample_html, "html.parser")
    container = soup.select("div.notowania_cat")[0]

    for row in container.select("tbody tr"):
        row.decompose()

    with pytest.raises(ValueError, match="No product rows"):
        parse_product_rows(soup.encode())


def test_content_hash_ignores_unused_columns(sample_html):
    soup = BeautifulSoup(sample_html, "html.parser")
    row = soup.select_one("tbody tr")

    assert row is not None

    cells = row.find_all("td")

    cells[0].string = "99"
    cells[5].string = "999.99 zł"
    cells[6].string = "888.88 zł"
    cells[7].string = "777.77 zł"

    original_records = parse_product_rows(sample_html)
    modified_records = parse_product_rows(soup.encode())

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
    modified_records[0]["min_price_raw"] = "22.00 zł"

    assert calculate_content_hash(records) != calculate_content_hash(
        modified_records
    )


def test_build_extracted_dataframe(sample_html):
    df = build_extracted_dataframe(sample_html, EXTRACTED_AT)

    assert df.shape == (5, 12)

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
    assert df["publication_id"].eq("elizowka:2026-11-24").all()
    assert df["publication_date"].eq(date(2026, 11, 24)).all()
    assert df["extracted_at"].eq(pd.Timestamp(EXTRACTED_AT)).all()
    assert df["origin_raw"].isna().all()
    assert df["content_hash"].nunique() == 1


def test_new_publication_date_with_unchanged_prices(sample_html):
    updated_html = sample_html.replace(
        b"24 listopada 2026",
        b"30 listopada 2026",
    )

    first_df = build_extracted_dataframe(sample_html, EXTRACTED_AT)

    second_df = build_extracted_dataframe(
        updated_html,
        EXTRACTED_AT + timedelta(days=1),
    )

    assert first_df["publication_id"].iloc[0] != second_df["publication_id"].iloc[0]
    assert first_df["content_hash"].iloc[0] == second_df["content_hash"].iloc[0]


def test_reject_naive_extraction_timestamp(sample_html):
    naive_timestamp = datetime(2026, 11, 30, 14, 30)

    with pytest.raises(ValueError, match="timezone-aware"):
        build_extracted_dataframe(sample_html, naive_timestamp)