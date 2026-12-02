
import pytest

from wholesale_procurement.storage.s3_config import (
    S3Settings,
    load_s3_settings,
)


def test_default_settings():
    assert load_s3_settings({}) == S3Settings(
        enabled=False,
        region="eu-north-1",
        bucket="",
    )


def test_enabled_settings():
    environment = {
        "S3_UPLOAD_ENABLED": "true",
        "AWS_DEFAULT_REGION": "eu-north-1",
        "S3_BUCKET_NAME": "test-bucket",
    }

    assert load_s3_settings(environment) == S3Settings(
        enabled=True,
        region="eu-north-1",
        bucket="test-bucket",
    )


@pytest.mark.parametrize(
    "value",
    ["false", " FALSE "],
)
def test_disabled_upload(value):
    settings = load_s3_settings({
        "S3_UPLOAD_ENABLED": value,
    })

    assert settings.enabled is False


@pytest.mark.parametrize(
    "value",
    ["invalid", ""],
)
def test_invalid_enabled_value(value):
    with pytest.raises(
        ValueError,
        match="S3_UPLOAD_ENABLED",
    ):
        load_s3_settings({
            "S3_UPLOAD_ENABLED": value,
        })


@pytest.mark.parametrize(
    "bucket",
    ["", "   "],
)
def test_missing_bucket(bucket):
    with pytest.raises(
        ValueError,
        match="S3_BUCKET_NAME",
    ):
        load_s3_settings({
            "S3_UPLOAD_ENABLED": "true",
            "S3_BUCKET_NAME": bucket,
        })


def test_missing_region():
    with pytest.raises(
        ValueError,
        match="AWS_DEFAULT_REGION",
    ):
        load_s3_settings({
            "S3_UPLOAD_ENABLED": "true",
            "S3_BUCKET_NAME": "test-bucket",
            "AWS_DEFAULT_REGION": "",
        })


def test_load_from_environment(monkeypatch):
    monkeypatch.setenv(
        "S3_UPLOAD_ENABLED",
        "TRUE",
    )

    monkeypatch.setenv(
        "AWS_DEFAULT_REGION",
        "eu-north-1",
    )

    monkeypatch.setenv(
        "S3_BUCKET_NAME",
        "test-bucket",
    )

    assert load_s3_settings() == S3Settings(
        enabled=True,
        region="eu-north-1",
        bucket="test-bucket",
    )
