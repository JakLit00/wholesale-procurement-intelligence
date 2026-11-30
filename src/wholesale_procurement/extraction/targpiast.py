import re
from datetime import datetime

import pandas as pd
from bs4 import BeautifulSoup

from wholesale_procurement.extraction.common import calculate_records_hash

MARKET_CODE = "targpiast"
SOURCE_URL = "https://www.targpiast.com.pl/pl/notowania-cenowe"

SELECT_ID = "priceListDropDownList"
TABLE_SELECTOR = "div.table-responsive table"
PUBLICATION_DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"

EXPECTED_HEADERS = [
    "Nazwa produktu",
    "Cena",
    "Jednostka",
]

RAW_COLUMNS = (
    "product_name_raw",
    "packaging_raw",
    "price_range_raw",
)

PRICE_NUMBER = r"\d+(?:[.,]\d+)?"

PRICE_RANGE_PATTERN = re.compile(
    rf"({PRICE_NUMBER})\s*[-–—]\s*({PRICE_NUMBER})"
)


def validate_publication(
    html: bytes,
    source_publication_id: str,
    publication_datetime_raw: str,
) -> datetime:
    if not source_publication_id.isdecimal():
        raise ValueError("Invalid Targpiast publication ID.")

    published_at = datetime.strptime(
        publication_datetime_raw,
        PUBLICATION_DATETIME_FORMAT,
    )

    soup = BeautifulSoup(html, "html.parser")
    dropdown = soup.select_one(f"#{SELECT_ID}")

    if dropdown is None:
        raise ValueError("Targpiast publication dropdown not found.")

    matching_options = [
        option
        for option in dropdown.select("option")
        if option.get("value") == source_publication_id
    ]

    if len(matching_options) != 1:
        raise ValueError(
            f"Expected one option for publication {source_publication_id}."
        )

    option_text = matching_options[0].get_text(strip=True)

    if option_text != publication_datetime_raw:
        raise ValueError("Targpiast publication datetime mismatch.")

    return published_at


def split_price_range(
    price_range_raw: str,
) -> tuple[str | None, str | None]:
    match = PRICE_RANGE_PATTERN.fullmatch(price_range_raw.strip())

    # Unrecognized cells remain in price_range_raw for later classification.
    if match is None:
        return None, None

    return match.group(1), match.group(2)


def parse_product_rows(html: bytes) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    tables = soup.select(TABLE_SELECTOR)

    if len(tables) != 1:
        raise ValueError(
            f"Expected one Targpiast price table, found {len(tables)}."
        )

    table = tables[0]
    rows = table.find_all("tr")

    if not rows:
        raise ValueError("Targpiast price table is empty.")

    headers = [
        cell.get_text(" ", strip=True)
        for cell in rows[0].find_all(
            ["th", "td"],
            recursive=False,
        )
    ]

    if headers != EXPECTED_HEADERS:
        raise ValueError(
            f"Unexpected Targpiast table headers: {headers}"
        )

    records = []

    for row in rows[1:]:
        cells = row.find_all("td", recursive=False)

        if len(cells) != len(EXPECTED_HEADERS):
            raise ValueError(
                "Unexpected number of columns in Targpiast product row."
            )

        values = [cell.get_text(strip=True) for cell in cells]

        records.append(
            {
                "product_name_raw": values[0],
                "packaging_raw": values[2],
                "price_range_raw": values[1],
            }
        )

    if not records:
        raise ValueError("No Targpiast product records found.")

    return records


def calculate_content_hash(records: list[dict[str, str]]) -> str:
    return calculate_records_hash(records, RAW_COLUMNS)


def build_extracted_dataframe(
    html: bytes,
    extracted_at: datetime,
    source_publication_id: str,
    publication_datetime_raw: str,
) -> pd.DataFrame:
    if extracted_at.utcoffset() is None:
        raise ValueError("Extraction timestamp must be timezone-aware.")

    published_at = validate_publication(
        html,
        source_publication_id,
        publication_datetime_raw,
    )

    records = parse_product_rows(html)

    # A date alone cannot distinguish multiple releases on the same day.
    publication_id = f"{MARKET_CODE}:{source_publication_id}"
    content_hash = calculate_content_hash(records)

    df = pd.DataFrame.from_records(records).astype("string")

    df.insert(0, "market_code", MARKET_CODE)
    df.insert(1, "source_url", SOURCE_URL)
    df.insert(2, "publication_id", publication_id)
    df.insert(3, "publication_date", published_at.date())
    df.insert(
        4,
        "publication_time",
        pd.Series(
            [published_at.time()] * len(df),
            index=df.index,
            dtype="object",
        ),
    )
    df.insert(5, "extracted_at", pd.Timestamp(extracted_at).tz_convert("UTC"))
    df.insert(6, "content_hash", content_hash)

    df.insert(
        7,
        "category_raw",
        pd.Series(pd.NA, index=df.index, dtype="string"),
    )

    df.insert(
        9,
        "origin_raw",
        pd.Series(pd.NA, index=df.index, dtype="string"),
    )

    price_bounds = [
        split_price_range(record["price_range_raw"])
        for record in records
    ]

    df["min_price_raw"] = pd.Series(
        [bounds[0] for bounds in price_bounds],
        index=df.index,
        dtype="string",
    )

    df["max_price_raw"] = pd.Series(
        [bounds[1] for bounds in price_bounds],
        index=df.index,
        dtype="string",
    )

    return df