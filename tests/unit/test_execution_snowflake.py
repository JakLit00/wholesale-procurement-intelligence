from unittest.mock import Mock

import pytest

from wholesale_procurement import execution
from wholesale_procurement.storage.s3_config import S3Settings
from wholesale_procurement.warehouse.config import SnowflakeSettings

BATCH_ID = "a" * 64


@pytest.fixture
def dependencies(monkeypatch):
    mocks = {
        "load_snowflake_settings": Mock(
            return_value=SnowflakeSettings(
                enabled=True,
                account="test-account",
            )
        ),
        "load_s3_settings": Mock(
            return_value=S3Settings(
                enabled=True,
                region="eu-north-1",
                bucket="test-bucket",
            )
        ),
        "create_s3_client": Mock(),
        "load_published_manifest": Mock(
            return_value={"batch_id": BATCH_ID}
        ),
        "create_snowflake_connection": Mock(),
        "load_batch": Mock(return_value=True),
    }

    for name, mock in mocks.items():
        monkeypatch.setattr(execution, name, mock)

    return mocks


def test_snowflake_disabled(dependencies):
    dependencies["load_snowflake_settings"].return_value = (
        SnowflakeSettings(enabled=False, account="")
    )

    result = execution.load_batch_to_snowflake(BATCH_ID)

    assert result == {
        "snowflake_enabled": False,
        "snowflake_batch_loaded": False,
        "snowflake_batch_skipped": False,
    }

    dependencies["load_s3_settings"].assert_not_called()
    dependencies["create_s3_client"].assert_not_called()
    dependencies["create_snowflake_connection"].assert_not_called()


def test_reject_disabled_s3(dependencies):
    dependencies["load_s3_settings"].return_value = S3Settings(
        enabled=False,
        region="eu-north-1",
        bucket="",
    )

    with pytest.raises(ValueError, match="requires S3 publication"):
        execution.load_batch_to_snowflake(BATCH_ID)

    dependencies["create_s3_client"].assert_not_called()
    dependencies["create_snowflake_connection"].assert_not_called()


@pytest.mark.parametrize("loaded", [True, False])
def test_load_batch(dependencies, tmp_path, loaded):
    dependencies["load_batch"].return_value = loaded

    client = dependencies["create_s3_client"].return_value
    connection = dependencies["create_snowflake_connection"].return_value
    manifest = dependencies["load_published_manifest"].return_value

    result = execution.load_batch_to_snowflake(
        BATCH_ID,
        output_directory=tmp_path,
    )

    assert result == {
        "snowflake_enabled": True,
        "snowflake_batch_loaded": loaded,
        "snowflake_batch_skipped": not loaded,
    }

    dependencies["create_s3_client"].assert_called_once_with(
        "eu-north-1"
    )

    dependencies["load_published_manifest"].assert_called_once_with(
        client=client,
        bucket="test-bucket",
        output_directory=tmp_path,
        batch_id=BATCH_ID,
    )

    dependencies["create_snowflake_connection"].assert_called_once_with(
        "test-account"
    )

    dependencies["load_batch"].assert_called_once_with(
        connection=connection,
        manifest=manifest,
    )

    client.close.assert_called_once()
    connection.close.assert_called_once()


def test_manifest_validation_failure(dependencies):
    dependencies["load_published_manifest"].side_effect = ValueError(
        "Manifest mismatch"
    )

    with pytest.raises(ValueError, match="Manifest mismatch"):
        execution.load_batch_to_snowflake(BATCH_ID)

    client = dependencies["create_s3_client"].return_value
    client.close.assert_called_once()

    dependencies["create_snowflake_connection"].assert_not_called()
    dependencies["load_batch"].assert_not_called()


def test_connection_failure(dependencies):
    dependencies["create_snowflake_connection"].side_effect = RuntimeError(
        "Authentication failed"
    )

    with pytest.raises(RuntimeError, match="Authentication failed"):
        execution.load_batch_to_snowflake(BATCH_ID)

    client = dependencies["create_s3_client"].return_value
    client.close.assert_called_once()

    dependencies["load_batch"].assert_not_called()


def test_loading_failure(dependencies):
    dependencies["load_batch"].side_effect = RuntimeError(
        "Loading failed"
    )

    with pytest.raises(RuntimeError, match="Loading failed"):
        execution.load_batch_to_snowflake(BATCH_ID)

    client = dependencies["create_s3_client"].return_value
    connection = dependencies["create_snowflake_connection"].return_value

    client.close.assert_called_once()
    connection.close.assert_called_once()