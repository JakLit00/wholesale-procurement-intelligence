import re

import pyarrow as pa

from wholesale_procurement.storage.schemas import DATASET_SCHEMAS

DATABASE = "WHOLESALE_PROCUREMENT"
LANDING_SCHEMA = f"{DATABASE}.LANDING"
PROCESSED_STAGE = f"@{LANDING_SCHEMA}.PROCESSED_S3_STAGE"

DATASET_KEYS = {
    "extraction_events": "extraction_event_id",
    "publication_versions": "publication_version_id",
    "metadata_revisions": "metadata_revision_id",
    "observations": "observation_id",
    "quarantine": "observation_id",
}


def snowflake_type(data_type: pa.DataType) -> str:
    if data_type == pa.string():
        return "VARCHAR"

    if data_type == pa.int64():
        return "NUMBER(19,0)"

    if data_type == pa.bool_():
        return "BOOLEAN"

    if data_type == pa.date32():
        return "DATE"

    if data_type == pa.time64("us"):
        return "TIME(6)"

    if data_type == pa.timestamp("us", tz="UTC"):
        return "TIMESTAMP_TZ(6)"

    if pa.types.is_decimal128(data_type):
        if 0 <= data_type.scale <= data_type.precision <= 38:
            return f"NUMBER({data_type.precision},{data_type.scale})"

    raise ValueError(f"Unsupported Arrow data type: {data_type}")


def build_insert_sql(dataset_name: str, batch_id: str) -> str:
    if dataset_name not in DATASET_KEYS:
        raise ValueError(f"Unsupported dataset: {dataset_name}")

    if re.fullmatch(r"[0-9a-f]{64}", batch_id) is None:
        raise ValueError("Invalid batch ID.")

    schema = DATASET_SCHEMAS[dataset_name]
    table = f"{LANDING_SCHEMA}.{dataset_name.upper()}"

    columns = ["BATCH_ID"]
    expressions = ["CAST(? AS VARCHAR(64))"]

    for field in schema:
        columns.append(field.name.upper())

        source = f"$1:{field.name}"
        target_type = snowflake_type(field.type)

        # Normalize VARIANT null values before casting.
        expression = (
            f"CASE WHEN IS_NULL_VALUE({source}) THEN NULL "
            f"ELSE {source}::{target_type} END"
        )

        expressions.append(expression)

    column_sql = ",\n    ".join(columns)
    select_sql = ",\n    ".join(expressions)

    return (
        f"INSERT INTO {table} (\n"
        f"    {column_sql}\n"
        f")\n"
        f"SELECT\n"
        f"    {select_sql}\n"
        f"FROM {PROCESSED_STAGE}/{batch_id}/{dataset_name}.parquet"
    )

def build_validation_sql(dataset_name: str) -> str:
    if dataset_name not in DATASET_KEYS:
        raise ValueError(f"Unsupported dataset: {dataset_name}")

    table = f"{LANDING_SCHEMA}.{dataset_name.upper()}"
    key = DATASET_KEYS[dataset_name].upper()

    return (
        "SELECT\n"
        "    COUNT(*) AS ROW_COUNT,\n"
        f"    COUNT(DISTINCT {key}) AS UNIQUE_COUNT\n"
        f"FROM {table}\n"
        "WHERE BATCH_ID = ?"
    )