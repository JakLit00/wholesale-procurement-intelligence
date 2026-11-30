from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from bs4 import BeautifulSoup
from selenium.webdriver.remote.webdriver import WebDriver

from wholesale_procurement.extraction import targpiast_backfill as backfill
from wholesale_procurement.extraction.targpiast import TABLE_SELECTOR
from wholesale_procurement.extraction.targpiast_browser import (
    load_snapshot,
    save_snapshot,
)
from wholesale_procurement.versioning.identity import (
    build_publication_version_id,
)

FIXTURE_PATH = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "targpiast_sample.html"
)

START_DATE = date(2026, 11, 1)
END_DATE = date(2026, 11, 30)

EXTRACTED_AT = datetime(
    2026, 11, 30, 16, tzinfo=UTC
)

PUBLICATION_ID = "1411"
PUBLICATION_DATETIME = "2026-11-27 08:32:36"


@pytest.fixture
def sample_html() -> bytes:
    return FIXTURE_PATH.read_bytes()


@pytest.mark.parametrize(
    ("limit", "expected_ids"),
    [
        (1, ["1411"]),
        (None, ["1411", "1410", "1409"]),
    ],
)
def test_refresh_revisits_completed_publications(
    sample_html: bytes,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    limit: int | None,
    expected_ids: list[str],
) -> None:
    driver = MagicMock(spec=WebDriver)
    driver.page_source = sample_html.decode("utf-8")

    original_path = save_snapshot(
        html=sample_html,
        extracted_at=EXTRACTED_AT,
        source_publication_id=PUBLICATION_ID,
        publication_datetime_raw=PUBLICATION_DATETIME,
        output_directory=tmp_path,
    )

    original_html = original_path.read_bytes()
    original_metadata = original_path.with_suffix(
        ".json"
    ).read_bytes()

    monkeypatch.setattr(
        backfill,
        "open_price_page",
        MagicMock(),
    )

    monkeypatch.setattr(
        backfill,
        "sleep",
        MagicMock(),
    )

    downloaded_ids: list[str] = []
    downloaded_paths: list[Path] = []

    def fake_extract(
        driver,
        output_directory,
        source_publication_id,
        expected_publication_datetime,
    ):
        downloaded_ids.append(source_publication_id)

        extracted_at = EXTRACTED_AT + timedelta(
            minutes=len(downloaded_ids)
        )

        html_path = save_snapshot(
            html=sample_html,
            extracted_at=extracted_at,
            source_publication_id=source_publication_id,
            publication_datetime_raw=expected_publication_datetime,
            output_directory=output_directory,
        )

        downloaded_paths.append(html_path)

        return html_path, load_snapshot(html_path)

    monkeypatch.setattr(
        backfill,
        "extract_publication",
        fake_extract,
    )

    downloaded = backfill.run_backfill(
        driver=driver,
        output_directory=tmp_path,
        start_date=START_DATE,
        end_date=END_DATE,
        limit=limit,
        refresh=True,
    )

    assert downloaded == len(expected_ids)
    assert downloaded_ids == expected_ids

    assert len(list(tmp_path.glob("*.html"))) == (
        len(expected_ids) + 1
    )

    assert len(list(tmp_path.glob("*.json"))) == (
        len(expected_ids) + 1
    )

    # Refresh must preserve the original extraction.
    assert original_path.read_bytes() == original_html

    assert original_path.with_suffix(
        ".json"
    ).read_bytes() == original_metadata

    original = load_snapshot(original_path)
    repeated = load_snapshot(downloaded_paths[0])

    assert original["publication_id"].equals(
        repeated["publication_id"]
    )

    assert original["content_hash"].equals(
        repeated["content_hash"]
    )

    assert not original["extracted_at"].equals(
        repeated["extracted_at"]
    )


def test_refresh_preserves_corrected_content(
    sample_html: bytes,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    driver = MagicMock(spec=WebDriver)
    driver.page_source = sample_html.decode("utf-8")

    original_path = save_snapshot(
        html=sample_html,
        extracted_at=EXTRACTED_AT,
        source_publication_id=PUBLICATION_ID,
        publication_datetime_raw=PUBLICATION_DATETIME,
        output_directory=tmp_path,
    )

    original = load_snapshot(original_path)

    original_hash = str(
        original["content_hash"].iloc[0]
    )

    original_price = str(
        original["price_range_raw"].dropna().iloc[0]
    )

    corrected_price = "987,00 - 988,00"

    soup = BeautifulSoup(
        sample_html,
        "html.parser",
    )

    table = soup.select_one(TABLE_SELECTOR)

    assert table is not None

    # Simulate a source price correction without changing publication metadata.
    for cell in table.select("td"):
        if original_price in (
            cell.get_text(strip=True),
            cell.get_text(" ", strip=True),
        ):
            cell.clear()
            cell.append(corrected_price)
            break
    else:
        pytest.fail("Could not locate the original price cell.")

    corrected_html = str(soup).encode("utf-8")

    monkeypatch.setattr(
        backfill,
        "open_price_page",
        MagicMock(),
    )

    monkeypatch.setattr(
        backfill,
        "sleep",
        MagicMock(),
    )

    def fake_extract(
        driver,
        output_directory,
        source_publication_id,
        expected_publication_datetime,
    ):
        html_path = save_snapshot(
            html=corrected_html,
            extracted_at=EXTRACTED_AT + timedelta(hours=1),
            source_publication_id=source_publication_id,
            publication_datetime_raw=expected_publication_datetime,
            output_directory=output_directory,
        )

        return html_path, load_snapshot(html_path)

    monkeypatch.setattr(
        backfill,
        "extract_publication",
        fake_extract,
    )

    downloaded = backfill.run_backfill(
        driver=driver,
        output_directory=tmp_path,
        start_date=START_DATE,
        end_date=END_DATE,
        limit=1,
        refresh=True,
    )

    assert downloaded == 1

    snapshots = sorted(tmp_path.glob("*.html"))

    assert len(snapshots) == 2
    assert snapshots[0] == original_path
    assert len(list(tmp_path.glob("*.json"))) == 2

    corrected = load_snapshot(snapshots[1])

    corrected_hash = str(
        corrected["content_hash"].iloc[0]
    )

    assert original["publication_id"].equals(
        corrected["publication_id"]
    )

    assert original["publication_date"].equals(
        corrected["publication_date"]
    )

    assert original["publication_time"].equals(
        corrected["publication_time"]
    )

    assert len(original) == len(corrected)
    assert original_hash != corrected_hash

    original_version_id = build_publication_version_id(
        "targpiast",
        f"targpiast:{PUBLICATION_ID}",
        original_hash,
    )

    corrected_version_id = build_publication_version_id(
        "targpiast",
        f"targpiast:{PUBLICATION_ID}",
        corrected_hash,
    )

    assert original_version_id != corrected_version_id

    # The correction must not modify the previously saved publication.
    assert original_path.read_bytes() == sample_html
    assert original.equals(load_snapshot(original_path))