import re
from datetime import date, datetime

import pandas as pd
from bs4 import BeautifulSoup

from wholesale_procurement.extraction.common import (
    calculate_records_hash,
    fetch_source_html,
)

MARKET_CODE = "wgro"
SOURCE_URL = "https://wgro.com.pl/notowania-cenowe-maly-hurt/"

EXPECTED_HEADERS = [
    "Artykuł",
    "Pochodzenie",
    "Gramatura",
    "Cena min.",
    "Cena max.",
    "Cena śr.",
    "Zmiana",
    "Cena min. X",
    "Cena max. X",
    "Cena śr. X",
    "Zmiana ceny",
]

RAW_COLUMNS = (
    "product_name_raw",
    "origin_raw",
    "packaging_raw",
    "min_price_raw",
    "max_price_raw",
)


def fetch_html() -> tuple[bytes, datetime]:
    return fetch_source_html(
        source_url=SOURCE_URL,
        source_name="WGRO",
    )


def parse_publication_date(html: bytes) -> date:
    soup = BeautifulSoup(html, "html.parser")
    heading = soup.select_one("h3#wdt-table-title-132")

    if heading is None:
        raise ValueError("WGRO publication heading not found.")

    text = heading.get_text(" ", strip=True)
    match = re.search(
        r"z dnia\s+(\d{2}\.\d{2}\.\d{4})",
        text,
    )

    if match is None:
        raise ValueError("WGRO publication date not found.")

    return datetime.strptime(
        match.group(1),
        "%d.%m.%Y",
    ).date()


def parse_product_rows(html: bytes) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")

    table = soup.select_one(
        'table[data-wpdatatable_id="132"]'
    )

    if table is None:
        raise ValueError("WGRO price table not found.")

    rows = table.find_all("tr")

    if not rows:
        raise ValueError("WGRO price table is empty.")

    headers = [
        cell.get_text(" ", strip=True)
        for cell in rows[0].find_all(
            ["th", "td"],
            recursive=False,
        )
    ]

    if headers != EXPECTED_HEADERS:
        raise ValueError(
            f"Unexpected WGRO table headers: {headers}"
        )

    records = []

    for row in rows[1:]:
        cells = row.find_all("td", recursive=False)

        if len(cells) != len(EXPECTED_HEADERS):
            raise ValueError(
                "Unexpected number of columns in WGRO product row."
            )

        # Only the current bounds are used, not source averages or comparison columns.
        values = [
            cell.get_text(strip=True)
            for cell in cells[:5]
        ]

        records.append(
            {
                "product_name_raw": values[0],
                "origin_raw": values[1],
                "packaging_raw": values[2],
                "min_price_raw": values[3],
                "max_price_raw": values[4],
            }
        )

    if not records:
        raise ValueError("No WGRO product records found.")

    return records


def calculate_content_hash(records: list[dict[str, str]]) -> str:
    return calculate_records_hash(records, RAW_COLUMNS)


def build_extracted_dataframe(
    html: bytes,
    extracted_at: datetime,
) -> pd.DataFrame:
    if extracted_at.utcoffset() is None:
        raise ValueError(
            "Extraction timestamp must be timezone-aware."
        )

    publication_date = parse_publication_date(html)
    records = parse_product_rows(html)

    publication_id = f"{MARKET_CODE}:{publication_date.isoformat()}"
    content_hash = calculate_content_hash(records)

    df = pd.DataFrame.from_records(records).astype("string")

    df.insert(0, "market_code", MARKET_CODE)
    df.insert(1, "source_url", SOURCE_URL)
    df.insert(2, "publication_id", publication_id)
    df.insert(3, "publication_date", publication_date)
    df.insert(4, "extracted_at", pd.Timestamp(extracted_at).tz_convert("UTC"))
    df.insert(5, "content_hash", content_hash)

    df.insert(
        6,
        "category_raw",
        pd.Series(pd.NA, index=df.index, dtype="string"),
    )

    return df