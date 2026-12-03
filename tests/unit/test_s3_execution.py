from pathlib import Path
from unittest.mock import Mock

import pytest

from wholesale_procurement import execution
from wholesale_procurement.storage.s3_config import S3Settings
from wholesale_procurement.storage.s3_publication import UploadSummary

BATCH_ID = "a" * 64
RAW_DIRECTORY = Path("data/raw")
PROCESSED_DIRECTORY = Path("data/processed")


@pytest.fixture
def s3_dependencies(monkeypatch):
    client = Mock()

    client_factory = Mock(return_value=client)

    raw_publisher = Mock(
        return_value=UploadSummary(
            uploaded=10,
            skipped=20,
        )
    )

    processed_publisher = Mock(
        return_value=UploadSummary(
            uploaded=7,
            skipped=0,
        )
    )

    monkeypatch.setattr(
        execution,
        "create_s3_client",
        client_factory,
    )

    monkeypatch.setattr(
        execution,
        "publish_raw_archive",
        raw_publisher,
    )

    monkeypatch.setattr(
        execution,
        "publish_processed_batch",
        processed_publisher,
    )

    return client, client_factory, raw_publisher, processed_publisher


def test_disabled_s3_publication(
    monkeypatch,
    s3_dependencies,
):
    monkeypatch.setattr(
        execution,
        "load_s3_settings",
        lambda: S3Settings(
            enabled=False,
            region="eu-north-1",
            bucket="",
        ),
    )

    _, client_factory, raw_publisher, processed_publisher = s3_dependencies

    result = execution.publish_archive_to_s3(BATCH_ID)

    assert result == {
        "s3_enabled": False,
        "s3_raw_uploaded": 0,
        "s3_raw_skipped": 0,
        "s3_processed_uploaded": 0,
        "s3_processed_skipped": 0,
    }

    client_factory.assert_not_called()
    raw_publisher.assert_not_called()
    processed_publisher.assert_not_called()


def test_enabled_s3_publication(
    monkeypatch,
    s3_dependencies,
):
    monkeypatch.setattr(
        execution,
        "load_s3_settings",
        lambda: S3Settings(
            enabled=True,
            region="eu-north-1",
            bucket="test-bucket",
        ),
    )

    client, client_factory, raw_publisher, processed_publisher = s3_dependencies

    result = execution.publish_archive_to_s3(BATCH_ID)

    assert result == {
        "s3_enabled": True,
        "s3_raw_uploaded": 10,
        "s3_raw_skipped": 20,
        "s3_processed_uploaded": 7,
        "s3_processed_skipped": 0,
    }

    client_factory.assert_called_once_with("eu-north-1")

    raw_publisher.assert_called_once_with(
        client=client,
        bucket="test-bucket",
        raw_directory=RAW_DIRECTORY,
    )

    processed_publisher.assert_called_once_with(
        client=client,
        bucket="test-bucket",
        output_directory=PROCESSED_DIRECTORY,
        batch_id=BATCH_ID,
    )

    client.close.assert_called_once()


def test_raw_publication_failure(
    monkeypatch,
    s3_dependencies,
):
    monkeypatch.setattr(
        execution,
        "load_s3_settings",
        lambda: S3Settings(
            enabled=True,
            region="eu-north-1",
            bucket="test-bucket",
        ),
    )

    client, _, raw_publisher, processed_publisher = s3_dependencies

    raw_publisher.side_effect = RuntimeError("Raw upload failed")

    with pytest.raises(RuntimeError, match="Raw upload failed"):
        execution.publish_archive_to_s3(BATCH_ID)

    # Derived datasets must not be published after a raw upload failure.
    processed_publisher.assert_not_called()
    client.close.assert_called_once()


def test_processed_publication_failure(
    monkeypatch,
    s3_dependencies,
):
    monkeypatch.setattr(
        execution,
        "load_s3_settings",
        lambda: S3Settings(
            enabled=True,
            region="eu-north-1",
            bucket="test-bucket",
        ),
    )

    client, _, raw_publisher, processed_publisher = s3_dependencies

    processed_publisher.side_effect = RuntimeError(
        "Processed upload failed"
    )

    with pytest.raises(RuntimeError, match="Processed upload failed"):
        execution.publish_archive_to_s3(BATCH_ID)

    raw_publisher.assert_called_once()
    client.close.assert_called_once()