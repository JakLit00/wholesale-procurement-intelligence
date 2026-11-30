from datetime import UTC, date, datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.remote.webdriver import WebDriver

from wholesale_procurement.extraction import targpiast_backfill as backfill
from wholesale_procurement.extraction.targpiast_browser import (
    load_snapshot,
    save_snapshot,
)

FIXTURE_PATH = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "targpiast_sample.html"
)

START_DATE = date(2026, 11, 1)
END_DATE = date(2026, 11, 30)
EXTRACTED_AT = datetime(2026, 11, 30, 16, 0, tzinfo=UTC)


@pytest.fixture
def sample_html() -> bytes:
    return FIXTURE_PATH.read_bytes()


def test_get_archive_publications(sample_html):
    publications = backfill.get_archive_publications(
        sample_html,
        START_DATE,
        END_DATE,
    )

    assert publications == [
        ("1411", "2026-11-27 08:32:36"),
        ("1410", "2026-11-18 10:30:14"),
        ("1409", "2026-11-18 08:00:00"),
    ]


def test_filter_publications_by_date(sample_html):
    publications = backfill.get_archive_publications(
        sample_html,
        date(2026, 11, 18),
        date(2026, 11, 18),
    )

    assert publications == [
        ("1410", "2026-11-18 10:30:14"),
        ("1409", "2026-11-18 08:00:00"),
    ]


def test_reject_inverted_date_range(sample_html):
    with pytest.raises(ValueError, match="Start date"):
        backfill.get_archive_publications(
            sample_html,
            END_DATE,
            START_DATE,
        )


def test_reject_duplicate_archive_id(sample_html):
    html = sample_html.replace(
        b"</select>",
        b'<option value="1411">2026-11-27 08:32:36</option></select>',
    )

    with pytest.raises(ValueError, match="Duplicate archive publication ID"):
        backfill.get_archive_publications(
            html,
            START_DATE,
            END_DATE,
        )


def test_missing_archive_dropdown(sample_html):
    html = sample_html.replace(
        b'id="priceListDropDownList"',
        b'id="unknown"',
    )

    with pytest.raises(ValueError, match="publication dropdown not found"):
        backfill.get_archive_publications(
            html,
            START_DATE,
            END_DATE,
        )


def test_completed_publications_ignore_invalid_snapshots(
    sample_html,
    tmp_path,
):
    save_snapshot(
        html=sample_html,
        extracted_at=EXTRACTED_AT,
        source_publication_id="1411",
        publication_datetime_raw="2026-11-27 08:32:36",
        output_directory=tmp_path,
    )

    incomplete_path = tmp_path / "incomplete.html"
    incomplete_path.write_bytes(sample_html)

    completed = backfill.get_completed_publications(tmp_path)

    assert completed == {
        ("targpiast:1411", "2026-11-27 08:32:36")
    }

    assert incomplete_path.is_file()


def test_backfill_resumes_without_duplicate_downloads(
    sample_html,
    tmp_path,
    monkeypatch,
):
    driver = MagicMock(spec=WebDriver)
    driver.page_source = sample_html.decode("utf-8")

    save_snapshot(
        html=sample_html,
        extracted_at=EXTRACTED_AT,
        source_publication_id="1411",
        publication_datetime_raw="2026-11-27 08:32:36",
        output_directory=tmp_path,
    )

    monkeypatch.setattr(backfill, "open_price_page", MagicMock())
    monkeypatch.setattr(backfill, "sleep", MagicMock())

    def fake_extract(
        driver,
        output_directory,
        source_publication_id,
        expected_publication_datetime,
    ):
        extracted_at = datetime.now(UTC)

        html_path = save_snapshot(
            html=sample_html,
            extracted_at=extracted_at,
            source_publication_id=source_publication_id,
            publication_datetime_raw=expected_publication_datetime,
            output_directory=output_directory,
        )

        return html_path, load_snapshot(html_path)

    extract_mock = MagicMock(side_effect=fake_extract)

    monkeypatch.setattr(
        backfill,
        "extract_publication",
        extract_mock,
    )

    first_run = backfill.run_backfill(
        driver,
        tmp_path,
        START_DATE,
        END_DATE,
        limit=1,
    )

    second_run = backfill.run_backfill(
        driver,
        tmp_path,
        START_DATE,
        END_DATE,
        limit=1,
    )

    third_run = backfill.run_backfill(
        driver,
        tmp_path,
        START_DATE,
        END_DATE,
    )

    assert first_run == 1
    assert second_run == 1
    assert third_run == 0

    assert extract_mock.call_count == 2

    downloaded_ids = [
        invocation.kwargs["source_publication_id"]
        for invocation in extract_mock.call_args_list
    ]

    assert downloaded_ids == ["1410", "1409"]

    assert len(list(tmp_path.glob("*.html"))) == 3
    assert len(list(tmp_path.glob("*.json"))) == 3


def test_backfill_stops_after_extraction_failure(
    sample_html,
    tmp_path,
    monkeypatch,
):
    driver = MagicMock(spec=WebDriver)
    driver.page_source = sample_html.decode("utf-8")

    monkeypatch.setattr(backfill, "open_price_page", MagicMock())
    monkeypatch.setattr(backfill, "sleep", MagicMock())

    extract_mock = MagicMock(
        side_effect=TimeoutException("Publication timeout.")
    )

    monkeypatch.setattr(
        backfill,
        "extract_publication",
        extract_mock,
    )

    with pytest.raises(TimeoutException):
        backfill.run_backfill(
            driver,
            tmp_path,
            START_DATE,
            END_DATE,
        )

    assert extract_mock.call_count == 1
    assert not list(tmp_path.iterdir())


def test_reject_invalid_backfill_limit(tmp_path):
    driver = MagicMock(spec=WebDriver)

    with pytest.raises(ValueError, match="limit must be positive"):
        backfill.run_backfill(
            driver,
            tmp_path,
            START_DATE,
            END_DATE,
            limit=0,
        )

    driver.get.assert_not_called()