from datetime import timedelta
from unittest.mock import MagicMock

import pytest
import requests

from wholesale_procurement.extraction.zjazdowa import (
    MAX_HTML_BYTES,
    REQUEST_TIMEOUT,
    SOURCE_URL,
    USER_AGENT,
    fetch_html,
)


@pytest.fixture
def mock_response(monkeypatch):
    response = MagicMock()
    response.status_code = 200
    response.headers = {
        "Content-Type": "text/html; charset=utf-8",
    }
    response.iter_content.return_value = [b"<html></html>"]

    mock_get = MagicMock()
    mock_get.return_value.__enter__.return_value = response

    monkeypatch.setattr(requests, "get", mock_get)

    return response, mock_get


def test_fetch_html_success(mock_response):
    response, mock_get = mock_response

    html, extracted_at = fetch_html()

    assert html == b"<html></html>"
    assert extracted_at.utcoffset() == timedelta(0)

    mock_get.assert_called_once_with(
        SOURCE_URL,
        headers={"User-Agent": USER_AGENT},
        timeout=REQUEST_TIMEOUT,
        stream=True,
        allow_redirects=False,
    )

    response.raise_for_status.assert_called_once()


def test_fetch_html_http_error(mock_response):
    response, _ = mock_response

    response.status_code = 503
    response.raise_for_status.side_effect = requests.HTTPError(
        "Service unavailable"
    )

    with pytest.raises(requests.HTTPError):
        fetch_html()


def test_fetch_html_redirect(mock_response):
    response, _ = mock_response

    response.status_code = 302

    with pytest.raises(ValueError, match="Unexpected Zjazdowa HTTP status"):
        fetch_html()


def test_fetch_html_invalid_content_type(mock_response):
    response, _ = mock_response

    response.headers = {
        "Content-Type": "application/json",
    }

    with pytest.raises(ValueError, match="Unexpected Zjazdowa content type"):
        fetch_html()


def test_fetch_html_size_limit(mock_response):
    response, _ = mock_response

    response.iter_content.return_value = [
        b"x" * MAX_HTML_BYTES,
        b"x",
    ]

    with pytest.raises(ValueError, match="exceeds the size limit"):
        fetch_html()


def test_fetch_html_empty_response(mock_response):
    response, _ = mock_response

    response.iter_content.return_value = []

    with pytest.raises(ValueError, match="Empty Zjazdowa response"):
        fetch_html()


def test_fetch_html_timeout(mock_response):
    _, mock_get = mock_response

    mock_get.side_effect = requests.Timeout("Connection timed out")

    with pytest.raises(requests.Timeout):
        fetch_html()