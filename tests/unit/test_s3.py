import base64
import hashlib
from io import BytesIO
from unittest.mock import Mock, call

import boto3
import pytest
from botocore.exceptions import ClientError
from botocore.response import StreamingBody
from botocore.stub import ANY, Stubber

from wholesale_procurement.storage.s3 import (
    S3IntegrityError,
    upload_file,
)

BUCKET = "test-bucket"
KEY = "raw/zjazdowa/sample.html"
CONTENT = b"<html>Sample market data</html>"


@pytest.fixture
def s3_client():
    return boto3.client(
        "s3",
        region_name="eu-north-1",
        aws_access_key_id="testing",
        aws_secret_access_key="testing",
    )


@pytest.fixture
def source_file(tmp_path):
    path = tmp_path / "sample.html"
    path.write_bytes(CONTENT)
    return path


def expected_put_params():
    return {
        "Bucket": BUCKET,
        "Key": KEY,
        "Body": ANY,
        "ContentLength": len(CONTENT),
        "ChecksumSHA256": base64.b64encode(
            hashlib.sha256(CONTENT).digest()
        ).decode("ascii"),
        "ServerSideEncryption": "AES256",
        "IfNoneMatch": "*",
    }


def test_upload_new_object(s3_client, source_file):
    with Stubber(s3_client) as stubber:
        stubber.add_response(
            "put_object",
            {},
            expected_put_params(),
        )

        assert upload_file(
            s3_client, BUCKET, KEY, source_file
        ) is True

        stubber.assert_no_pending_responses()


@pytest.mark.parametrize(
    "remote_content, matches",
    [
        (CONTENT, True),
        (b"Different content", False),
    ],
)
def test_existing_object(
    s3_client,
    source_file,
    remote_content,
    matches,
):
    with Stubber(s3_client) as stubber:
        stubber.add_client_error(
            "put_object",
            service_error_code="PreconditionFailed",
            http_status_code=412,
            expected_params=expected_put_params(),
        )

        stubber.add_response(
            "get_object",
            {
                "Body": StreamingBody(
                    BytesIO(remote_content),
                    len(remote_content),
                ),
                "ContentLength": len(remote_content),
            },
            {
                "Bucket": BUCKET,
                "Key": KEY,
            },
        )

        if matches:
            assert upload_file(
                s3_client, BUCKET, KEY, source_file
            ) is False
        else:
            with pytest.raises(S3IntegrityError):
                upload_file(
                    s3_client, BUCKET, KEY, source_file
                )

        stubber.assert_no_pending_responses()


def test_access_denied(s3_client, source_file):
    with Stubber(s3_client) as stubber:
        stubber.add_client_error(
            "put_object",
            service_error_code="AccessDenied",
            http_status_code=403,
            expected_params=expected_put_params(),
        )

        with pytest.raises(ClientError, match="AccessDenied"):
            upload_file(
                s3_client, BUCKET, KEY, source_file
            )

        stubber.assert_no_pending_responses()


@pytest.mark.parametrize(
    "key",
    [
        "exports/sample.html",
        "raw/../sample.html",
        "raw//sample.html",
        "raw\\sample.html",
    ],
)
def test_invalid_object_key(
    s3_client,
    source_file,
    key,
):
    with Stubber(s3_client):
        with pytest.raises(ValueError):
            upload_file(
                s3_client, BUCKET, key, source_file
            )


def test_missing_file(s3_client, tmp_path):
    with Stubber(s3_client):
        with pytest.raises(ValueError):
            upload_file(
                s3_client,
                BUCKET,
                KEY,
                tmp_path / "missing.html",
            )

@pytest.mark.parametrize("conflicts", [1, 2])
def test_retry_write_conflict(
    s3_client,
    source_file,
    monkeypatch,
    conflicts,
):
    sleeper = Mock()

    monkeypatch.setattr(
        "wholesale_procurement.storage.s3.sleep",
        sleeper,
    )

    with Stubber(s3_client) as stubber:
        for _ in range(conflicts):
            stubber.add_client_error(
                "put_object",
                service_error_code="ConditionalRequestConflict",
                http_status_code=409,
                expected_params=expected_put_params(),
            )

        stubber.add_response(
            "put_object",
            {},
            expected_put_params(),
        )

        assert upload_file(
            s3_client, BUCKET, KEY, source_file
        ) is True

        stubber.assert_no_pending_responses()

    assert sleeper.call_args_list == [
        call(0.5 * (2 ** attempt))
        for attempt in range(conflicts)
    ]


def test_write_conflict_attempts_exhausted(
    s3_client,
    source_file,
    monkeypatch,
):
    sleeper = Mock()

    monkeypatch.setattr(
        "wholesale_procurement.storage.s3.sleep",
        sleeper,
    )

    with Stubber(s3_client) as stubber:
        for _ in range(3):
            stubber.add_client_error(
                "put_object",
                service_error_code="ConditionalRequestConflict",
                http_status_code=409,
                expected_params=expected_put_params(),
            )

        with pytest.raises(
            ClientError,
            match="ConditionalRequestConflict",
        ):
            upload_file(
                s3_client, BUCKET, KEY, source_file
            )

        stubber.assert_no_pending_responses()

    assert sleeper.call_args_list == [
        call(0.5),
        call(1.0),
    ]
