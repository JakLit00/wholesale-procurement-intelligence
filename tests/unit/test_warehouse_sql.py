import pyarrow as pa
import pytest

from wholesale_procurement.storage.schemas import DATASET_SCHEMAS
from wholesale_procurement.warehouse.sql import (
    DATASET_KEYS,
    build_insert_sql,
    build_validation_sql,
    snowflake_type,
)

BATCH_ID = "a" * 64


@pytest.mark.parametrize(
    ("arrow_type", "expected"),
    [
        (pa.string(), "VARCHAR"),
        (pa.int64(), "NUMBER(19,0)"),
        (pa.bool_(), "BOOLEAN"),
        (pa.date32(), "DATE"),
        (pa.time64("us"), "TIME(6)"),
        (pa.timestamp("us", tz="UTC"), "TIMESTAMP_TZ(6)"),
        (pa.decimal128(18, 6), "NUMBER(18,6)"),
        (pa.decimal128(38, 28), "NUMBER(38,28)"),
    ],
)
def test_snowflake_type(arrow_type, expected):
    assert snowflake_type(arrow_type) == expected


@pytest.mark.parametrize(
    "arrow_type",
    [
        pa.float64(),
        pa.int32(),
        pa.timestamp("ms"),
        pa.decimal128(18, -2),
    ],
)
def test_reject_unsupported_type(arrow_type):
    with pytest.raises(ValueError, match="Unsupported Arrow data type"):
        snowflake_type(arrow_type)


@pytest.mark.parametrize("dataset_name", sorted(DATASET_SCHEMAS))
def test_build_insert_sql(dataset_name):
    sql = build_insert_sql(dataset_name, BATCH_ID)

    table = f"WHOLESALE_PROCUREMENT.LANDING.{dataset_name.upper()}"
    columns = ["BATCH_ID"] + [
        field.name.upper()
        for field in DATASET_SCHEMAS[dataset_name]
    ]

    expected_columns = ",\n    ".join(columns)

    assert sql.startswith(
        f"INSERT INTO {table} (\n    {expected_columns}\n)"
    )

    assert sql.count("?") == 1
    assert "CAST(? AS VARCHAR(64))" in sql

    assert sql.endswith(
        f"PROCESSED_S3_STAGE/{BATCH_ID}/{dataset_name}.parquet"
    )

    for field in DATASET_SCHEMAS[dataset_name]:
        source = f"$1:{field.name}"
        target_type = snowflake_type(field.type)

        assert (
            f"CASE WHEN IS_NULL_VALUE({source}) THEN NULL "
            f"ELSE {source}::{target_type} END"
        ) in sql


def test_dataset_keys_match_schemas():
    assert set(DATASET_KEYS) == set(DATASET_SCHEMAS)

    for dataset_name, key in DATASET_KEYS.items():
        field = DATASET_SCHEMAS[dataset_name].field(key)

        assert field.type == pa.string()
        assert not field.nullable


@pytest.mark.parametrize(
    "dataset_name",
    [
        "unknown",
        "../observations",
        "observations; DROP TABLE OPS.ACTIVE_BATCH",
    ],
)
def test_reject_invalid_dataset(dataset_name):
    with pytest.raises(ValueError, match="Unsupported dataset"):
        build_insert_sql(dataset_name, BATCH_ID)


@pytest.mark.parametrize(
    "batch_id",
    [
        "",
        "a" * 63,
        "a" * 65,
        "g" * 64,
        "A" * 64,
        "../invalid",
        BATCH_ID + "'",
    ],
)
def test_reject_invalid_batch_id(batch_id):
    with pytest.raises(ValueError, match="Invalid batch ID"):
        build_insert_sql("observations", batch_id)


@pytest.mark.parametrize("dataset_name", sorted(DATASET_SCHEMAS))
def test_build_validation_sql(dataset_name):
    sql = build_validation_sql(dataset_name)

    table = f"WHOLESALE_PROCUREMENT.LANDING.{dataset_name.upper()}"
    key = DATASET_KEYS[dataset_name].upper()

    assert "COUNT(*) AS ROW_COUNT" in sql
    assert f"COUNT(DISTINCT {key}) AS UNIQUE_COUNT" in sql
    assert f"FROM {table}" in sql
    assert sql.endswith("WHERE BATCH_ID = ?")
    assert sql.count("?") == 1


def test_reject_invalid_validation_dataset():
    with pytest.raises(ValueError, match="Unsupported dataset"):
        build_validation_sql("unknown")