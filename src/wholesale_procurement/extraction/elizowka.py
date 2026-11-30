import re
from datetime import date, datetime

import pandas as pd
from bs4 import BeautifulSoup

from wholesale_procurement.extraction.common import (
    calculate_records_hash,
    fetch_source_html,
)

MARKET_CODE = "elizowka"
SOURCE_URL = "https://www.elizowka.pl/notowania-cen-produktow"

POLISH_MONTHS = {
    "stycznia": 1,
    "lutego": 2,
    "marca": 3,
    "kwietnia": 4,
    "maja": 5,
    "czerwca": 6,
    "lipca": 7,
    "sierpnia": 8,
    "września": 9,
    "października": 10,
    "listopada": 11,
    "grudnia": 12,
}

EXPECTED_HEADERS = [
    "Lp.",
    "Produkt",
    "jm.",
    "Cena minimalna",
    "Cena maksymalna",
    "Cena średnia",
    "Cena średnia z poprz. notowania",
    "Różnica",
]

EXPECTED_CATEGORIES = {
    "grzyby",
    "warzywa",
    "owoce",
    "art. spożywcze",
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
        source_name="Elizowka",
    )


def parse_publication_date(html: bytes) -> date:
    soup = BeautifulSoup(html, "html.parser")
    matches = []

    for element in soup.select("div.data"):
        text = element.get_text(" ", strip=True).casefold()

        match = re.fullmatch(
            r"(\d{1,2})\s+([a-ząćęłńóśźż]+)\s+(\d{4})",
            text,
        )

        if match:
            matches.append(match)

    if not matches:
        raise ValueError("Elizowka publication date not found.")

    if len(matches) != 1:
        raise ValueError("Multiple Elizowka publication dates found.")

    day, month_name, year = matches[0].groups()
    month = POLISH_MONTHS.get(month_name)

    if month is None:
        raise ValueError(f"Unknown Polish month: {month_name}")

    return date(int(year), month, int(day))


def parse_product_rows(html: bytes) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    records = []
    detected_categories = set()

    for container in soup.select("div.notowania_cat"):
        heading = container.select_one("span.notowania_header")
        table = container.select_one("table.elizowka_table")

        if heading is None:
            raise ValueError("Elizowka table category not found.")

        category = heading.get_text(strip=True)
        category_key = category.casefold()

        if category_key in detected_categories:
            raise ValueError(f"Duplicate Elizowka category: {category}")

        detected_categories.add(category_key)

        if table is None:
            raise ValueError(f"Missing Elizowka table in category '{category}'.")

        headers = [
            " ".join(cell.get_text(" ", strip=True).split())
            for cell in table.select("thead th")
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

            # Source averages and changes are excluded; the midpoint is derived later.
            records.append(
                {
                    "category_raw": category,
                    "product_name_raw": values[1],
                    "packaging_raw": values[2],
                    "min_price_raw": values[3],
                    "max_price_raw": values[4],
                }
            )

    if not records:
        raise ValueError("No Elizowka product records found.")

    if detected_categories != EXPECTED_CATEGORIES:
        missing = EXPECTED_CATEGORIES - detected_categories
        unexpected = detected_categories - EXPECTED_CATEGORIES

        raise ValueError(
            f"Unexpected Elizowka categories. "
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

    df.insert(
        8,
        "origin_raw",
        pd.Series(pd.NA, index=df.index, dtype="string"),
    )

    return df