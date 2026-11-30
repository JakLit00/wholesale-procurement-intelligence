import re
from datetime import date, datetime

import pandas as pd
from bs4 import BeautifulSoup

from wholesale_procurement.extraction.common import (
    MAX_HTML_BYTES,
    REQUEST_TIMEOUT,
    USER_AGENT,
    calculate_records_hash,
    fetch_source_html,
)

MARKET_CODE = "zjazdowa"
SOURCE_URL = "https://www.zjazdowa.com.pl/pl/serwis-cenowy/"


EXPECTED_HEADERS = [
    "Nazwa",
    "Opakowanie",
    "Cena Min. [zł]",
    "Cena Max. [zł]",
]

EXPECTED_CATEGORIES = {
    "owoce importowane",
    "owoce krajowe",
    "warzywa importowane",
    "warzywa krajowe",
    "zioła",
}

RAW_COLUMNS = (
    "category_raw",
    "product_name_raw",
    "packaging_raw",
    "min_price_raw",
    "max_price_raw",
)

def fetch_html() -> tuple[bytes, datetime]:
    return fetch_source_html(
        source_url=SOURCE_URL,
        source_name="Zjazdowa",
        user_agent=USER_AGENT,
        timeout=REQUEST_TIMEOUT,
        max_html_bytes=MAX_HTML_BYTES,
    )

def parse_publication_date(html: bytes) -> date:
    soup = BeautifulSoup(html, "html.parser")

    for paragraph in soup.select("p.text-right"):
        text = paragraph.get_text(" ", strip=True)

        match = re.search(
            r"Data ostatniej modyfikacji:\s*(\d{2}-\d{2}-\d{4})",
            text,
        )

        if match:
            return datetime.strptime(
                match.group(1),
                "%d-%m-%Y",
            ).date()

    raise ValueError("Zjazdowa publication date not found.")


def parse_product_rows(html: bytes) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    records = []
    detected_categories = set()

    for container in soup.select("div.col-sm-6"):
        heading = container.find("h3", recursive=False)
        table = container.find("table", recursive=False)

        if table is None:
            continue

        if heading is None:
            raise ValueError("Zjazdowa table category not found.")

        category = heading.get_text(strip=True)
        category_key = category.casefold()

        if category_key in detected_categories:
            raise ValueError(f"Duplicate Zjazdowa category: {category}")

        detected_categories.add(category_key)

        headers = [
            cell.get_text(strip=True)
            for cell in table.select("thead tr th")
        ]

        if headers != EXPECTED_HEADERS:
            raise ValueError(
                f"Unexpected table headers in category '{category}': {headers}"
            )

        rows = table.select("tbody tr")

        if not rows:
            raise ValueError(f"No product rows in category '{category}'.")

        for row in rows:
            cells = row.find_all("td", recursive=False)

            if len(cells) != len(EXPECTED_HEADERS):
                raise ValueError(
                    f"Unexpected number of columns in category '{category}'."
                )

            values = [cell.get_text(strip=True) for cell in cells]

            records.append(
                {
                    "category_raw": category,
                    "product_name_raw": values[0],
                    "packaging_raw": values[1],
                    "min_price_raw": values[2],
                    "max_price_raw": values[3],
                }
            )

    if not records:
        raise ValueError("No Zjazdowa product records found.")

    if detected_categories != EXPECTED_CATEGORIES:
        missing = EXPECTED_CATEGORIES - detected_categories
        unexpected = detected_categories - EXPECTED_CATEGORIES

        raise ValueError(
            f"Unexpected Zjazdowa categories. "
            f"Missing: {sorted(missing)}, "
            f"Unexpected: {sorted(unexpected)}"
        )

    return records

def calculate_content_hash(records: list[dict[str, str]]) -> str:
    return calculate_records_hash(records, RAW_COLUMNS)

def build_extracted_dataframe(
    html: bytes,
    extracted_at: datetime,
) -> pd.DataFrame:
    if extracted_at.utcoffset() is None:
        raise ValueError("Extraction timestamp must be timezone-aware.")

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

    return df