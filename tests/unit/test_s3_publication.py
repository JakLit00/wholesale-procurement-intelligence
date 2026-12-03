from unittest.mock import Mock, call

import pytest

from wholesale_procurement.storage import s3_publication
from wholesale_procurement.storage.s3_publication import (
    UploadSummary,
    collect_raw_files,
    publish_raw_archive,
)


@pytest.fixture
def raw_directory(tmp_path):
    directory = tmp_path / "raw"
    directory.mkdir()

    return directory


def create_raw_file(
    raw_directory,
    market,
    filename,
):
    directory = raw_directory / market
    directory.mkdir(exist_ok=True)

    path = directory / filename
    path.write_text("Sample source data", encoding="utf-8")

    return path


def test_collect_raw_files(raw_directory):
    html_file = create_raw_file(
        raw_directory, "zjazdowa", "sample.html"
    )

    json_file = create_raw_file(
        raw_directory, "targpiast", "sample.json"
    )

    assert collect_raw_files(raw_directory) == [
        json_file,
        html_file,
    ]


def test_publish_raw_archive(
    raw_directory,
    monkeypatch,
):
    json_file = create_raw_file(
        raw_directory, "targpiast", "sample.json"
    )

    html_file = create_raw_file(
        raw_directory, "zjazdowa", "sample.html"
    )

    client = Mock()

    uploader = Mock(side_effect=[True, False])

    monkeypatch.setattr(
        s3_publication,
        "upload_file",
        uploader,
    )

    result = publish_raw_archive(
        client,
        "test-bucket",
        raw_directory,
    )

    assert result == UploadSummary(
        uploaded=1,
        skipped=1,
    )

    assert result.total == 2

    assert uploader.call_args_list == [
        call(
            client=client,
            bucket="test-bucket",
            key="raw/targpiast/sample.json",
            path=json_file,
        ),
        call(
            client=client,
            bucket="test-bucket",
            key="raw/zjazdowa/sample.html",
            path=html_file,
        ),
    ]


def test_publish_empty_archive(
    raw_directory,
    monkeypatch,
):
    uploader = Mock()

    monkeypatch.setattr(
        s3_publication,
        "upload_file",
        uploader,
    )

    result = publish_raw_archive(
        Mock(),
        "test-bucket",
        raw_directory,
    )

    assert result.total == 0
    uploader.assert_not_called()


@pytest.mark.parametrize(
    "market, filename",
    [
        ("unknown", "sample.html"),
        ("zjazdowa", "sample.txt"),
        ("wgro", "credentials.env"),
    ],
)
def test_invalid_raw_file(
    raw_directory,
    market,
    filename,
    monkeypatch,
):
    create_raw_file(
        raw_directory,
        "elizowka",
        "valid.html",
    )

    create_raw_file(
        raw_directory,
        market,
        filename,
    )

    uploader = Mock()

    monkeypatch.setattr(
        s3_publication,
        "upload_file",
        uploader,
    )

    with pytest.raises(
        ValueError,
        match="Invalid raw archive file",
    ):
        publish_raw_archive(
            Mock(),
            "test-bucket",
            raw_directory,
        )

    uploader.assert_not_called()


def test_missing_raw_directory(tmp_path):
    with pytest.raises(
        ValueError,
        match="Invalid raw directory",
    ):
        collect_raw_files(
            tmp_path / "missing"
        )


def test_upload_failure(
    raw_directory,
    monkeypatch,
):
    create_raw_file(
        raw_directory, "zjazdowa", "sample.html"
    )

    uploader = Mock(
        side_effect=RuntimeError("Upload failed")
    )

    monkeypatch.setattr(
        s3_publication,
        "upload_file",
        uploader,
    )

    with pytest.raises(
        RuntimeError,
        match="Upload failed",
    ):
        publish_raw_archive(
            Mock(),
            "test-bucket",
            raw_directory,
        )
