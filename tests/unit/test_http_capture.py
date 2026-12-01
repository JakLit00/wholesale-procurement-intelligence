from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import Mock

import pandas as pd
import pytest

from wholesale_procurement.extraction.http_capture import (
    HTTP_MARKETS,
    capture_http_market,
)

EXTRACTED_AT = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
HTML = b"<html>Sample market data</html>"
SNAPSHOT_NAME = "20261201T100000000000Z.html"


@pytest.fixture
def sample_records() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "publication_id": ["sample:2026-12-01"],
            "content_hash": ["a" * 64],
        }
    )


@pytest.mark.parametrize(
    "market_code",
    ["zjazdowa", "wgro", "elizowka"],
)
def test_capture_http_market(
    market_code: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    sample_records: pd.DataFrame,
) -> None:
    market = HTTP_MARKETS[market_code]

    fetch = Mock(return_value=(HTML, EXTRACTED_AT))
    parse = Mock(return_value=sample_records)

    monkeypatch.setattr(market, "fetch_html", fetch)
    monkeypatch.setattr(market, "build_extracted_dataframe", parse)

    output_path, records = capture_http_market(
        market_code,
        raw_directory=tmp_path,
    )

    assert output_path == tmp_path / market_code / SNAPSHOT_NAME
    assert output_path.read_bytes() == HTML

    pd.testing.assert_frame_equal(records, sample_records)

    fetch.assert_called_once_with()
    parse.assert_called_once_with(HTML, EXTRACTED_AT)


def test_unsupported_market(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Unsupported HTTP market"):
        capture_http_market(
            "unknown",
            raw_directory=tmp_path,
        )


def test_parser_failure_does_not_publish_snapshot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    market = HTTP_MARKETS["zjazdowa"]

    monkeypatch.setattr(
        market,
        "fetch_html",
        Mock(return_value=(HTML, EXTRACTED_AT)),
    )

    monkeypatch.setattr(
        market,
        "build_extracted_dataframe",
        Mock(side_effect=ValueError("Invalid source HTML.")),
    )

    with pytest.raises(ValueError, match="Invalid source HTML"):
        capture_http_market(
            "zjazdowa",
            raw_directory=tmp_path,
        )

    assert not list(tmp_path.rglob("*.html"))


def test_empty_records_do_not_publish_snapshot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    market = HTTP_MARKETS["wgro"]

    monkeypatch.setattr(
        market,
        "fetch_html",
        Mock(return_value=(HTML, EXTRACTED_AT)),
    )

    monkeypatch.setattr(
        market,
        "build_extracted_dataframe",
        Mock(return_value=pd.DataFrame()),
    )

    with pytest.raises(ValueError, match="No records extracted"):
        capture_http_market(
            "wgro",
            raw_directory=tmp_path,
        )

    assert not list(tmp_path.rglob("*.html"))


def test_existing_snapshot_is_not_overwritten(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    sample_records: pd.DataFrame,
) -> None:
    market = HTTP_MARKETS["elizowka"]

    monkeypatch.setattr(
        market,
        "fetch_html",
        Mock(return_value=(HTML, EXTRACTED_AT)),
    )

    monkeypatch.setattr(
        market,
        "build_extracted_dataframe",
        Mock(return_value=sample_records),
    )

    existing_path = tmp_path / "elizowka" / SNAPSHOT_NAME
    existing_path.parent.mkdir(parents=True)
    existing_path.write_bytes(b"Existing snapshot")

    with pytest.raises(FileExistsError):
        capture_http_market(
            "elizowka",
            raw_directory=tmp_path,
        )

    assert existing_path.read_bytes() == b"Existing snapshot"

    assert not list(
        existing_path.parent.glob(".snapshot-*")
    )