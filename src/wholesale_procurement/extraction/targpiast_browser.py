import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

from wholesale_procurement.extraction.common import MAX_HTML_BYTES
from wholesale_procurement.extraction.targpiast import (
    MARKET_CODE,
    PUBLICATION_DATETIME_FORMAT,
    SELECT_ID,
    SOURCE_URL,
    TABLE_SELECTOR,
    build_extracted_dataframe,
)

WAIT_TIMEOUT = 20
PAGE_LOAD_TIMEOUT = 30


def read_publication_option(option: WebElement) -> tuple[str, str]:
    publication_id = option.get_dom_attribute("value")
    publication_datetime = option.text.strip()

    if publication_id is None or not publication_id.isdecimal():
        raise ValueError("Invalid Targpiast publication ID.")

    datetime.strptime(
        publication_datetime,
        PUBLICATION_DATETIME_FORMAT,
    )

    return publication_id, publication_datetime


def get_selected_publication(driver: WebDriver) -> tuple[str, str]:
    dropdown = driver.find_element(By.ID, SELECT_ID)
    selected_option = Select(dropdown).first_selected_option

    return read_publication_option(selected_option)


def open_price_page(driver: WebDriver) -> None:
    driver.set_page_load_timeout(PAGE_LOAD_TIMEOUT)
    driver.get(SOURCE_URL)

    if driver.current_url != SOURCE_URL:
        raise ValueError(f"Unexpected Targpiast URL: {driver.current_url}")

    wait = WebDriverWait(driver, WAIT_TIMEOUT)

    wait.until(
        EC.element_to_be_clickable((By.ID, SELECT_ID))
    )

    wait.until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, TABLE_SELECTOR)
        )
    )


def select_publication(
    driver: WebDriver,
    source_publication_id: str,
) -> tuple[str, str]:
    if not source_publication_id.isdecimal():
        raise ValueError("Invalid requested publication ID.")

    wait = WebDriverWait(driver, WAIT_TIMEOUT)

    dropdown = wait.until(
        EC.element_to_be_clickable((By.ID, SELECT_ID))
    )

    matching_options = dropdown.find_elements(
        By.CSS_SELECTOR,
        f'option[value="{source_publication_id}"]',
    )

    if len(matching_options) != 1:
        raise ValueError(
            f"Expected one option for publication {source_publication_id}."
        )

    expected_publication = read_publication_option(
        matching_options[0]
    )

    if get_selected_publication(driver) == expected_publication:
        return expected_publication

    old_table = wait.until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, TABLE_SELECTOR)
        )
    )

    Select(dropdown).select_by_value(source_publication_id)

    # Different releases can have identical prices; wait for DOM replacement.
    wait.until(EC.staleness_of(old_table))

    wait.until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, TABLE_SELECTOR)
        )
    )

    wait.until(
        lambda browser: (
            get_selected_publication(browser) == expected_publication
        )
    )

    return expected_publication


def write_snapshot_file(
    path: Path,
    content: bytes,
) -> None:
    with path.open("xb") as file:
        file.write(content)

        # Flush staged content before making the file visible to readers.
        file.flush()
        os.fsync(file.fileno())


def save_snapshot(
    html: bytes,
    extracted_at: datetime,
    source_publication_id: str,
    publication_datetime_raw: str,
    output_directory: Path,
) -> Path:
    if extracted_at.utcoffset() is None:
        raise ValueError("Extraction timestamp must be timezone-aware.")

    if not html:
        raise ValueError("Empty Targpiast HTML.")

    if len(html) > MAX_HTML_BYTES:
        raise ValueError("Targpiast HTML exceeds the size limit.")

    extracted_at = extracted_at.astimezone(UTC)

    output_directory.mkdir(parents=True, exist_ok=True)

    timestamp = extracted_at.strftime("%Y%m%dT%H%M%S%fZ")

    html_path = output_directory / f"{timestamp}.html"
    metadata_path = output_directory / f"{timestamp}.json"

    for path in (html_path, metadata_path):
        if path.exists():
            raise FileExistsError(f"Snapshot file already exists: {path}")

    metadata = {
        "market_code": MARKET_CODE,
        "source_url": SOURCE_URL,
        "source_publication_id": source_publication_id,
        "publication_datetime_raw": publication_datetime_raw,
        "extracted_at": extracted_at.isoformat(),
        "html_sha256": hashlib.sha256(html).hexdigest(),
    }

    metadata_bytes = json.dumps(
        metadata,
        ensure_ascii=False,
        indent=4,
    ).encode("utf-8")

    # Stage both files on the same filesystem as their final destinations.
    with TemporaryDirectory(
        prefix=".snapshot-",
        dir=output_directory,
    ) as temporary_directory:
        staging_directory = Path(temporary_directory)

        staged_html = staging_directory / html_path.name
        staged_metadata = staging_directory / metadata_path.name

        write_snapshot_file(staged_html, html)
        write_snapshot_file(staged_metadata, metadata_bytes)

        # Hard links publish complete files without replacing existing snapshots.
        os.link(staged_metadata, metadata_path)

        try:
            # HTML is published last because readers discover snapshots by HTML files.
            os.link(staged_html, html_path)
        except OSError:
            # Roll back only metadata created by this invocation.
            metadata_path.unlink()
            raise

    return html_path


def load_snapshot(html_path: Path) -> pd.DataFrame:
    metadata_path = html_path.with_suffix(".json")

    if not html_path.is_file():
        raise FileNotFoundError(f"Missing HTML snapshot: {html_path}")

    if not metadata_path.is_file():
        raise FileNotFoundError(
            f"Missing snapshot metadata: {metadata_path}"
        )

    metadata = json.loads(
        metadata_path.read_text(encoding="utf-8")
    )

    required_fields = (
        "market_code",
        "source_url",
        "source_publication_id",
        "publication_datetime_raw",
        "extracted_at",
        "html_sha256",
    )

    if not isinstance(metadata, dict):
        raise ValueError("Invalid snapshot metadata structure.")

    for field in required_fields:
        if not isinstance(metadata.get(field), str):
            raise ValueError(
                f"Missing or invalid metadata field: {field}"
            )

    if metadata["market_code"] != MARKET_CODE:
        raise ValueError("Unexpected snapshot market code.")

    if metadata["source_url"] != SOURCE_URL:
        raise ValueError("Unexpected snapshot source URL.")

    extracted_at = datetime.fromisoformat(metadata["extracted_at"])

    if extracted_at.utcoffset() is None:
        raise ValueError("Snapshot timestamp must be timezone-aware.")

    expected_timestamp = extracted_at.astimezone(UTC).strftime(
        "%Y%m%dT%H%M%S%fZ"
    )

    if html_path.stem != expected_timestamp:
        raise ValueError("Snapshot filename timestamp mismatch.")

    html = html_path.read_bytes()

    if not html:
        raise ValueError("Empty HTML snapshot.")

    if len(html) > MAX_HTML_BYTES:
        raise ValueError("HTML snapshot exceeds the size limit.")

    # This checks the saved HTML bytes, not just the extracted product content.
    actual_hash = hashlib.sha256(html).hexdigest()

    if actual_hash != metadata["html_sha256"]:
        raise ValueError("HTML snapshot integrity check failed.")

    return build_extracted_dataframe(
        html=html,
        extracted_at=extracted_at,
        source_publication_id=metadata["source_publication_id"],
        publication_datetime_raw=metadata["publication_datetime_raw"],
    )


def extract_publication(
    driver: WebDriver,
    output_directory: Path,
    source_publication_id: str | None = None,
    expected_publication_datetime: str | None = None,
) -> tuple[Path, pd.DataFrame]:
    if source_publication_id is None:
        expected_publication = get_selected_publication(driver)
    else:
        expected_publication = select_publication(
            driver,
            source_publication_id,
        )

    if (
        expected_publication_datetime is not None
        and expected_publication[1] != expected_publication_datetime
    ):
        raise ValueError("Unexpected publication datetime.")

    if driver.current_url != SOURCE_URL:
        raise ValueError(f"Unexpected Targpiast URL: {driver.current_url}")

    wait = WebDriverWait(driver, WAIT_TIMEOUT)

    wait.until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, TABLE_SELECTOR)
        )
    )

    # Check both sides of capture to avoid pairing HTML with another release.
    if get_selected_publication(driver) != expected_publication:
        raise ValueError("Publication changed before HTML capture.")

    html = driver.page_source.encode("utf-8")
    extracted_at = datetime.now(UTC)

    if get_selected_publication(driver) != expected_publication:
        raise ValueError("Publication changed during HTML capture.")

    if not html:
        raise ValueError("Empty Targpiast HTML.")

    if len(html) > MAX_HTML_BYTES:
        raise ValueError("Targpiast HTML exceeds the size limit.")

    publication_id, publication_datetime = expected_publication

    df = build_extracted_dataframe(
        html=html,
        extracted_at=extracted_at,
        source_publication_id=publication_id,
        publication_datetime_raw=publication_datetime,
    )

    html_path = save_snapshot(
        html=html,
        extracted_at=extracted_at,
        source_publication_id=publication_id,
        publication_datetime_raw=publication_datetime,
        output_directory=output_directory,
    )

    return html_path, df