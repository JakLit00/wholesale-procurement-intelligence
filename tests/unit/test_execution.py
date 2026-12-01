from datetime import date, timedelta
from pathlib import Path
from unittest.mock import Mock

import pytest

from wholesale_procurement import execution

AS_OF_DATE = date(2026, 12, 1)


@pytest.mark.parametrize("lookback_days", [0, 7])
def test_capture_recent_targpiast(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    lookback_days: int,
) -> None:
    capture = Mock(return_value=2)

    monkeypatch.setattr(
        execution,
        "capture_targpiast",
        capture,
    )

    result = execution.capture_recent_targpiast(
        lookback_days=lookback_days,
        raw_directory=tmp_path,
        as_of_date=AS_OF_DATE,
    )

    assert result == 2

    capture.assert_called_once_with(
        start_date=AS_OF_DATE - timedelta(days=lookback_days),
        end_date=AS_OF_DATE,
        output_directory=tmp_path / "targpiast",
        headless=True,
        refresh=True,
    )


def test_capture_recent_targpiast_rejects_negative_lookback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    capture = Mock()

    monkeypatch.setattr(
        execution,
        "capture_targpiast",
        capture,
    )

    with pytest.raises(
        ValueError,
        match="Lookback days cannot be negative",
    ):
        execution.capture_recent_targpiast(
            lookback_days=-1,
        )

    capture.assert_not_called()


def test_extract_current_data_rejects_negative_lookback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http_capture = Mock()
    targpiast_capture = Mock()

    monkeypatch.setattr(
        execution,
        "capture_http_market",
        http_capture,
    )

    monkeypatch.setattr(
        execution,
        "capture_targpiast",
        targpiast_capture,
    )

    with pytest.raises(
        ValueError,
        match="Lookback days cannot be negative",
    ):
        execution.extract_current_data(
            lookback_days=-1,
        )

    http_capture.assert_not_called()
    targpiast_capture.assert_not_called()