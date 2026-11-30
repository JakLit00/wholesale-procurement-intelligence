import json
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock, call, sentinel

import pytest
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.remote.webdriver import WebDriver

from wholesale_procurement.extraction import targpiast_browser as browser

FIXTURE_PATH = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "targpiast_sample.html"
)

EXTRACTED_AT = datetime(2026, 11, 30, 15, 30, tzinfo=UTC)
PUBLICATION_ID = "1411"
PUBLICATION_DATETIME = "2026-11-27 08:32:36"

PUBLICATION = (PUBLICATION_ID, PUBLICATION_DATETIME)
HISTORICAL_PUBLICATION = ("1410", "2026-11-18 10:30:14")


@pytest.fixture
def sample_html() -> bytes:
    return FIXTURE_PATH.read_bytes()


@pytest.fixture
def snapshot_path(sample_html, tmp_path) -> Path:
    return browser.save_snapshot(
        html=sample_html,
        extracted_at=EXTRACTED_AT,
        source_publication_id=PUBLICATION_ID,
        publication_datetime_raw=PUBLICATION_DATETIME,
        output_directory=tmp_path,
    )


def test_save_and_load_snapshot(snapshot_path):
    assert snapshot_path.is_file()
    assert snapshot_path.with_suffix(".json").is_file()

    df = browser.load_snapshot(snapshot_path)

    assert df.shape == (5, 14)
    assert df["publication_id"].eq("targpiast:1411").all()
    assert df["content_hash"].nunique() == 1


def test_reject_missing_metadata(snapshot_path):
    snapshot_path.with_suffix(".json").unlink()

    with pytest.raises(FileNotFoundError, match="Missing snapshot metadata"):
        browser.load_snapshot(snapshot_path)


def test_reject_missing_html(snapshot_path):
    snapshot_path.unlink()

    with pytest.raises(FileNotFoundError, match="Missing HTML snapshot"):
        browser.load_snapshot(snapshot_path)


def test_reject_modified_html(snapshot_path):
    html = snapshot_path.read_bytes()
    # Byte integrity must detect edits even when extracted prices remain unchanged.
    snapshot_path.write_bytes(html + b"<!-- modified -->")

    with pytest.raises(ValueError, match="integrity check failed"):
        browser.load_snapshot(snapshot_path)


def test_reject_invalid_json(snapshot_path):
    metadata_path = snapshot_path.with_suffix(".json")
    metadata_path.write_text("{", encoding="utf-8")

    with pytest.raises(json.JSONDecodeError):
        browser.load_snapshot(snapshot_path)


def test_reject_missing_checksum(snapshot_path):
    metadata_path = snapshot_path.with_suffix(".json")

    metadata = json.loads(
        metadata_path.read_text(encoding="utf-8")
    )

    del metadata["html_sha256"]

    metadata_path.write_text(
        json.dumps(metadata),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="html_sha256"):
        browser.load_snapshot(snapshot_path)


def test_reject_filename_timestamp_mismatch(snapshot_path):
    metadata_path = snapshot_path.with_suffix(".json")

    metadata = json.loads(
        metadata_path.read_text(encoding="utf-8")
    )

    metadata["extracted_at"] = "2026-11-30T16:00:00+00:00"

    metadata_path.write_text(
        json.dumps(metadata),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="filename timestamp mismatch"):
        browser.load_snapshot(snapshot_path)


def test_snapshot_cannot_be_overwritten(snapshot_path, sample_html):
    original_html = snapshot_path.read_bytes()

    with pytest.raises(FileExistsError):
        browser.save_snapshot(
            html=sample_html,
            extracted_at=EXTRACTED_AT,
            source_publication_id=PUBLICATION_ID,
            publication_datetime_raw=PUBLICATION_DATETIME,
            output_directory=snapshot_path.parent,
        )

    assert snapshot_path.read_bytes() == original_html


def test_reject_naive_snapshot_timestamp(sample_html, tmp_path):
    with pytest.raises(ValueError, match="timezone-aware"):
        browser.save_snapshot(
            html=sample_html,
            extracted_at=EXTRACTED_AT.replace(tzinfo=None),
            source_publication_id=PUBLICATION_ID,
            publication_datetime_raw=PUBLICATION_DATETIME,
            output_directory=tmp_path,
        )

    assert not list(tmp_path.iterdir())


def test_extract_publication(sample_html, tmp_path, monkeypatch):
    driver = MagicMock(spec=WebDriver)
    driver.current_url = browser.SOURCE_URL
    driver.page_source = sample_html.decode("utf-8")

    monkeypatch.setattr(
        browser,
        "get_selected_publication",
        MagicMock(return_value=PUBLICATION),
    )

    monkeypatch.setattr(
        browser,
        "WebDriverWait",
        MagicMock(),
    )

    html_path, df = browser.extract_publication(
        driver=driver,
        output_directory=tmp_path,
    )

    assert html_path.is_file()
    assert html_path.with_suffix(".json").is_file()
    assert df.shape == (5, 14)

    loaded_df = browser.load_snapshot(html_path)

    assert df.equals(loaded_df)


def test_reject_publication_changed_during_capture(
    sample_html,
    tmp_path,
    monkeypatch,
):
    driver = MagicMock(spec=WebDriver)
    driver.current_url = browser.SOURCE_URL
    driver.page_source = sample_html.decode("utf-8")

    monkeypatch.setattr(
        browser,
        "get_selected_publication",
        MagicMock(
            side_effect=[
                PUBLICATION,
                PUBLICATION,
                HISTORICAL_PUBLICATION,
            ]
        ),
    )

    monkeypatch.setattr(
        browser,
        "WebDriverWait",
        MagicMock(),
    )

    with pytest.raises(ValueError, match="changed during HTML capture"):
        browser.extract_publication(
            driver=driver,
            output_directory=tmp_path,
        )

    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("selection_timeout", [False, True])
def test_select_historical_publication(
    monkeypatch,
    selection_timeout,
):
    driver = MagicMock(spec=WebDriver)
    dropdown = MagicMock()
    option = MagicMock()
    old_table = MagicMock()
    new_table = MagicMock()

    option.get_dom_attribute.return_value = "1410"
    option.text = HISTORICAL_PUBLICATION[1]

    dropdown.find_elements.return_value = [option]

    wait = MagicMock()

    if selection_timeout:
        wait.until.side_effect = [
            dropdown,
            old_table,
            TimeoutException("Table was not replaced."),
        ]
    else:
        wait.until.side_effect = [
            dropdown,
            old_table,
            True,
            new_table,
            True,
        ]

    select = MagicMock()
    staleness_of = MagicMock(return_value=sentinel.stale)

    monkeypatch.setattr(
        browser,
        "WebDriverWait",
        MagicMock(return_value=wait),
    )

    monkeypatch.setattr(
        browser,
        "Select",
        MagicMock(return_value=select),
    )

    monkeypatch.setattr(
        browser.EC,
        "staleness_of",
        staleness_of,
    )

    monkeypatch.setattr(
        browser,
        "get_selected_publication",
        MagicMock(return_value=PUBLICATION),
    )

    if selection_timeout:
        with pytest.raises(TimeoutException):
            browser.select_publication(driver, "1410")
    else:
        result = browser.select_publication(driver, "1410")
        assert result == HISTORICAL_PUBLICATION

    select.select_by_value.assert_called_once_with("1410")
    staleness_of.assert_called_once_with(old_table)

    assert call(sentinel.stale) in wait.until.call_args_list

def test_reject_unexpected_publication_datetime(
    tmp_path,
    monkeypatch,
):
    driver = MagicMock(spec=WebDriver)

    monkeypatch.setattr(
        browser,
        "select_publication",
        MagicMock(return_value=PUBLICATION),
    )

    with pytest.raises(ValueError, match="Unexpected publication datetime"):
        browser.extract_publication(
            driver=driver,
            output_directory=tmp_path,
            source_publication_id="1411",
            expected_publication_datetime="2026-11-28 08:32:36",
        )

    assert not list(tmp_path.iterdir())