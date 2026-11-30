from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest
from bs4 import BeautifulSoup

from wholesale_procurement.extraction.zjazdowa import (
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
    / "zjazdowa_sample.html"
)

EXTRACTED_AT = datetime(2026, 11, 30, 13, 0, tzinfo=UTC)


@pytest.fixture
def sample_html() -> bytes:
    return FIXTURE_PATH.read_bytes()


def test_parse_publication_date(sample_html):
    assert parse_publication_date(sample_html) == date(2026, 11, 30)


def test_missing_publication_date():
    with pytest.raises(ValueError, match="publication date not found"):
        parse_publication_date(b"<html><body></body></html>")


def test_invalid_publication_date(sample_html):
    html = sample_html.replace(b"30-11-2026", b"31-11-2026")

    with pytest.raises(ValueError):
        parse_publication_date(html)


def test_parse_product_rows(sample_html):
    records = parse_product_rows(sample_html)

    assert len(records) == 6

    assert records[0] == {
        "category_raw": "Owoce Importowane",
        "product_name_raw": "Ananas",
        "packaging_raw": "1,00 szt.",
        "min_price_raw": "5,00",
        "max_price_raw": "17,00",
    }

    assert len({record["category_raw"] for record in records}) == 5


def test_missing_category(sample_html):
    soup = BeautifulSoup(sample_html, "html.parser")
    soup.select("div.col-sm-6")[-1].decompose()

    with pytest.raises(ValueError, match="Unexpected Zjazdowa categories"):
        parse_product_rows(soup.encode())


def test_duplicate_category(sample_html):
    html = sample_html.replace(
        "<h3>Zioła</h3>".encode("utf-8"),
        b"<h3>Owoce Importowane</h3>",
    )

    with pytest.raises(ValueError, match="Duplicate Zjazdowa category"):
        parse_product_rows(html)


def test_unexpected_table_headers(sample_html):
    html = sample_html.replace(
        b"<th>Opakowanie</th>",
        b"<th>Unknown</th>",
        1,
    )

    with pytest.raises(ValueError, match="Unexpected table headers"):
        parse_product_rows(html)


def test_unexpected_number_of_columns(sample_html):
    html = sample_html.replace(b"<td>17,00</td>", b"", 1)

    with pytest.raises(ValueError, match="Unexpected number of columns"):
        parse_product_rows(html)


def test_empty_category(sample_html):
    soup = BeautifulSoup(sample_html, "html.parser")

    for row in soup.select("div.col-sm-6:last-of-type tbody tr"):
        row.decompose()

    with pytest.raises(ValueError, match="No product rows"):
        parse_product_rows(soup.encode())


def test_preserve_invalid_price_range(sample_html):
    records = parse_product_rows(sample_html)

    cucumber = next(
        record
        for record in records
        if record["product_name_raw"] == "Ogórek"
        and record["category_raw"] == "Warzywa krajowe"
    )

    assert cucumber["min_price_raw"] == "14,00"
    assert cucumber["max_price_raw"] == "13,00"


def test_content_hash_is_deterministic(sample_html):
    records = parse_product_rows(sample_html)

    first_hash = calculate_content_hash(records)
    second_hash = calculate_content_hash(records)

    assert first_hash == second_hash
    assert len(first_hash) == 64


def test_content_hash_ignores_record_order(sample_html):
    records = parse_product_rows(sample_html)

    assert calculate_content_hash(records) == calculate_content_hash(
        list(reversed(records))
    )


def test_content_hash_detects_price_change(sample_html):
    records = parse_product_rows(sample_html)

    modified_records = [record.copy() for record in records]
    modified_records[0]["min_price_raw"] = "5,50"

    assert calculate_content_hash(records) != calculate_content_hash(
        modified_records
    )


def test_build_extracted_dataframe(sample_html):
    df = build_extracted_dataframe(sample_html, EXTRACTED_AT)

    assert isinstance(df, pd.DataFrame)
    assert df.shape == (6, 11)

    assert list(df.columns) == [
        "market_code",
        "source_url",
        "publication_id",
        "publication_date",
        "extracted_at",
        "content_hash",
        "category_raw",
        "product_name_raw",
        "packaging_raw",
        "min_price_raw",
        "max_price_raw",
    ]

    assert df["market_code"].eq(MARKET_CODE).all()
    assert df["source_url"].eq(SOURCE_URL).all()
    assert df["publication_id"].eq("zjazdowa:2026-11-30").all()
    assert df["publication_date"].eq(date(2026, 11, 30)).all()
    assert df["extracted_at"].eq(pd.Timestamp(EXTRACTED_AT)).all()
    assert df["content_hash"].nunique() == 1


def test_content_hash_ignores_extraction_timestamp(sample_html):
    first_df = build_extracted_dataframe(sample_html, EXTRACTED_AT)

    second_df = build_extracted_dataframe(
        sample_html,
        EXTRACTED_AT + timedelta(hours=1),
    )

    assert first_df["content_hash"].iloc[0] == second_df["content_hash"].iloc[0]
    assert first_df["extracted_at"].iloc[0] != second_df["extracted_at"].iloc[0]


def test_new_publication_date_with_unchanged_prices(sample_html):
    updated_html = sample_html.replace(b"30-11-2026", b"01-12-2026")

    first_df = build_extracted_dataframe(sample_html, EXTRACTED_AT)
    second_df = build_extracted_dataframe(
        updated_html,
        EXTRACTED_AT + timedelta(days=1),
    )

    assert first_df["publication_id"].iloc[0] != second_df["publication_id"].iloc[0]
    assert first_df["content_hash"].iloc[0] == second_df["content_hash"].iloc[0]


def test_reject_naive_extraction_timestamp(sample_html):
    naive_timestamp = datetime(2026, 11, 30, 13, 0)

    with pytest.raises(ValueError, match="timezone-aware"):
        build_extracted_dataframe(sample_html, naive_timestamp)