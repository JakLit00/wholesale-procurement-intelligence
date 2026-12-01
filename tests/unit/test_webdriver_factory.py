from unittest.mock import patch

import pytest

from wholesale_procurement.extraction.webdriver_factory import (
    create_webdriver,
)

MODULE = "wholesale_procurement.extraction.webdriver_factory"


@pytest.mark.parametrize("headless", [False, True])
def test_create_local_webdriver(
    monkeypatch: pytest.MonkeyPatch,
    headless: bool,
) -> None:
    monkeypatch.delenv("SELENIUM_REMOTE_URL", raising=False)

    with (
        patch(f"{MODULE}.webdriver.Chrome") as chrome,
        patch(f"{MODULE}.webdriver.Remote") as remote,
    ):
        driver = create_webdriver(headless=headless)

        assert driver is chrome.return_value
        chrome.assert_called_once()
        remote.assert_not_called()

        options = chrome.call_args.kwargs["options"]

        assert "--window-size=1280,900" in options.arguments
        assert ("--headless" in options.arguments) == headless


@pytest.mark.parametrize("headless", [False, True])
def test_create_remote_webdriver(
    monkeypatch: pytest.MonkeyPatch,
    headless: bool,
) -> None:
    remote_url = "http://selenium:4444"

    monkeypatch.setenv("SELENIUM_REMOTE_URL", remote_url)

    with (
        patch(f"{MODULE}.webdriver.Chrome") as chrome,
        patch(f"{MODULE}.webdriver.Remote") as remote,
    ):
        driver = create_webdriver(headless=headless)

        assert driver is remote.return_value
        remote.assert_called_once()
        chrome.assert_not_called()

        arguments = remote.call_args.kwargs
        options = arguments["options"]

        assert arguments["command_executor"] == remote_url
        assert "--window-size=1280,900" in options.arguments
        assert ("--headless" in options.arguments) == headless


def test_empty_remote_url_uses_local_webdriver(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SELENIUM_REMOTE_URL", " ")

    with (
        patch(f"{MODULE}.webdriver.Chrome") as chrome,
        patch(f"{MODULE}.webdriver.Remote") as remote,
    ):
        driver = create_webdriver()

        assert driver is chrome.return_value
        remote.assert_not_called()