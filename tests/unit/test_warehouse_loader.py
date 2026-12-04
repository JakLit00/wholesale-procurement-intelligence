from unittest.mock import MagicMock, call

import pytest

from wholesale_procurement.warehouse.loader import (
    ACTIVE_BATCH,
    LOADED_BATCHES,
    PIPELINE_NAME,
    load_batch,
)
from wholesale_procurement.warehouse.sql import (
    DATASET_KEYS,
    build_insert_sql,
    build_validation_sql,
)

BATCH_ID = "a" * 64


@pytest.fixture
def manifest():
    return {
        "batch_id": BATCH_ID,
        "manifest_version": 1,
        "files": {
            name: {"row_count": 10}
            for name in DATASET_KEYS
        },
    }


@pytest.fixture
def database():
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value

    return connection, cursor


def test_load_new_batch(database, manifest):
    connection, cursor = database

    cursor.fetchone.side_effect = [
        (0,),
        *((10, 10) for _ in DATASET_KEYS),
    ]

    assert load_batch(connection, manifest) is True

    calls = cursor.execute.call_args_list

    assert calls[0] == call("ALTER SESSION SET TIMEZONE = 'UTC'")
    assert calls[1] == call("BEGIN TRANSACTION")
    assert calls[-1] == call("COMMIT")

    for dataset_name in DATASET_KEYS:
        cursor.execute.assert_any_call(
            build_insert_sql(dataset_name, BATCH_ID),
            (BATCH_ID,),
        )

        cursor.execute.assert_any_call(
            build_validation_sql(dataset_name),
            (BATCH_ID,),
        )

    assert f"INSERT INTO {LOADED_BATCHES}" in calls[-3].args[0]
    assert f"MERGE INTO {ACTIVE_BATCH}" in calls[-2].args[0]
    assert calls[-2].args[1] == (PIPELINE_NAME, BATCH_ID)

    assert call("ROLLBACK") not in calls


def test_skip_registered_batch(database, manifest):
    connection, cursor = database
    cursor.fetchone.return_value = (1,)

    assert load_batch(connection, manifest) is False

    calls = cursor.execute.call_args_list

    assert len(calls) == 4
    assert calls[-1] == call("ROLLBACK")


def test_reject_duplicate_registration(database, manifest):
    connection, cursor = database
    cursor.fetchone.return_value = (2,)

    with pytest.raises(ValueError, match="Duplicate batch registration"):
        load_batch(connection, manifest)

    assert cursor.execute.call_args == call("ROLLBACK")


@pytest.mark.parametrize(
    "validation_result",
    [
        (9, 9),
        (10, 9),
    ],
)
def test_rollback_on_validation_failure(
    database,
    manifest,
    validation_result,
):
    connection, cursor = database

    cursor.fetchone.side_effect = [
        (0,),
        validation_result,
    ]

    with pytest.raises(ValueError, match="Dataset validation failed"):
        load_batch(connection, manifest)

    calls = cursor.execute.call_args_list

    assert calls[-1] == call("ROLLBACK")
    assert call("COMMIT") not in calls

    assert not any(
        f"MERGE INTO {ACTIVE_BATCH}" in item.args[0]
        for item in calls
    )


def test_rollback_on_sql_failure(database, manifest):
    connection, cursor = database

    cursor.fetchone.return_value = (0,)

    def execute(sql, params=None):
        if sql.startswith("INSERT INTO"):
            raise RuntimeError("Database execution failed")

    cursor.execute.side_effect = execute

    with pytest.raises(RuntimeError, match="Database execution failed"):
        load_batch(connection, manifest)

    assert cursor.execute.call_args == call("ROLLBACK")

    assert call("COMMIT") not in cursor.execute.call_args_list


@pytest.mark.parametrize("row_count", [-1, "10", True])
def test_reject_invalid_row_count(database, manifest, row_count):
    connection, _ = database

    manifest["files"]["observations"]["row_count"] = row_count

    with pytest.raises(ValueError, match="Invalid row count"):
        load_batch(connection, manifest)

    connection.cursor.assert_not_called()