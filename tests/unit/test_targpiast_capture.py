from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from wholesale_procurement.extraction.targpiast_capture import (
    capture_targpiast,
)

MODULE = "wholesale_procurement.extraction.targpiast_capture"

START_DATE = date(2026, 11, 24)
END_DATE = date(2026, 12, 1)


@pytest.mark.parametrize(
    ("headless", "refresh"),
    [(True, False), (False, True)],
)
def test_capture_targpiast(
    tmp_path: Path,
    headless: bool,
    refresh: bool,
) -> None:
    driver = MagicMock()
    driver.__enter__.return_value = driver

    with (
        patch(f"{MODULE}.create_webdriver", return_value=driver) as factory,
        patch(f"{MODULE}.run_backfill", return_value=3) as backfill,
    ):
        result = capture_targpiast(
            start_date=START_DATE,
            end_date=END_DATE,
            output_directory=tmp_path,
            limit=3,
            headless=headless,
            refresh=refresh,
        )

    assert result == 3

    factory.assert_called_once_with(headless=headless)

    backfill.assert_called_once_with(
        driver=driver,
        output_directory=tmp_path,
        start_date=START_DATE,
        end_date=END_DATE,
        limit=3,
        refresh=refresh,
    )

    driver.__enter__.assert_called_once()
    driver.__exit__.assert_called_once_with(None, None, None)


def test_driver_context_exits_after_backfill_failure(
    tmp_path: Path,
) -> None:
    driver = MagicMock()
    driver.__enter__.return_value = driver
    driver.__exit__.return_value = False

    with (
        patch(f"{MODULE}.create_webdriver", return_value=driver),
        patch(
            f"{MODULE}.run_backfill",
            side_effect=RuntimeError("Extraction failed."),
        ),
    ):
        with pytest.raises(RuntimeError, match="Extraction failed"):
            capture_targpiast(
                start_date=START_DATE,
                end_date=END_DATE,
                output_directory=tmp_path,
            )

    driver.__exit__.assert_called_once()


def test_capture_targpiast_without_new_publications(
    tmp_path: Path,
) -> None:
    driver = MagicMock()
    driver.__enter__.return_value = driver

    with (
        patch(f"{MODULE}.create_webdriver", return_value=driver),
        patch(f"{MODULE}.run_backfill", return_value=0),
    ):
        result = capture_targpiast(
            start_date=START_DATE,
            end_date=END_DATE,
            output_directory=tmp_path,
        )

    assert result == 0