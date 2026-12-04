import io
import json
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError

from wholesale_procurement.warehouse import manifest

BATCH_ID = "a" * 64


@pytest.fixture
def published_batch(tmp_path, monkeypatch):
    payload = {
        "batch_id": BATCH_ID,
        "manifest_version": 1,
        "files": {},
    }

    batch_directory = tmp_path / "batches" / BATCH_ID
    batch_directory.mkdir(parents=True)

    (batch_directory / "manifest.json").write_text(
        json.dumps(payload),
        encoding="utf-8",
    )

    validator = Mock(return_value=batch_directory)

    monkeypatch.setattr(
        manifest,
        "validate_processed_batch",
        validator,
    )

    return payload, validator


def test_load_published_manifest(tmp_path, published_batch):
    payload, validator = published_batch
    body = io.BytesIO(json.dumps(payload).encode("utf-8"))

    client = Mock()
    client.get_object.return_value = {"Body": body}

    result = manifest.load_published_manifest(
        client, "test-bucket", tmp_path, BATCH_ID
    )

    assert result == payload
    assert body.closed

    validator.assert_called_once_with(
        output_directory=tmp_path,
        batch_id=BATCH_ID,
    )

    client.get_object.assert_called_once_with(
        Bucket="test-bucket",
        Key=f"processed/batches/{BATCH_ID}/manifest.json",
    )


def test_reject_mismatched_manifest(tmp_path, published_batch):
    client = Mock()
    body = io.BytesIO(b'{"manifest_version": 2}')
    client.get_object.return_value = {"Body": body}

    with pytest.raises(ValueError, match="manifest mismatch"):
        manifest.load_published_manifest(
            client, "test-bucket", tmp_path, BATCH_ID
        )

    assert body.closed


def test_reject_missing_manifest(tmp_path, published_batch):
    client = Mock()
    client.get_object.side_effect = ClientError(
        {"Error": {"Code": "NoSuchKey"}},
        "GetObject",
    )

    with pytest.raises(ClientError):
        manifest.load_published_manifest(
            client, "test-bucket", tmp_path, BATCH_ID
        )


def test_reject_invalid_json(tmp_path, published_batch):
    client = Mock()
    body = io.BytesIO(b"invalid JSON")
    client.get_object.return_value = {"Body": body}

    with pytest.raises(json.JSONDecodeError):
        manifest.load_published_manifest(
            client, "test-bucket", tmp_path, BATCH_ID
        )

    assert body.closed


def test_reject_invalid_batch_id(tmp_path):
    client = Mock()

    with pytest.raises(ValueError, match="Invalid batch ID"):
        manifest.load_published_manifest(
            client, "test-bucket", tmp_path, "../invalid"
        )

    client.get_object.assert_not_called()


def test_reject_invalid_local_batch(tmp_path, published_batch):
    _, validator = published_batch
    validator.side_effect = ValueError("Invalid local batch")

    client = Mock()

    with pytest.raises(ValueError, match="Invalid local batch"):
        manifest.load_published_manifest(
            client, "test-bucket", tmp_path, BATCH_ID
        )

    client.get_object.assert_not_called()