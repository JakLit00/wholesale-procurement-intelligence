import json
import re

from wholesale_procurement.storage.batches import MANIFEST_VERSION
from wholesale_procurement.warehouse.sql import (
    DATABASE,
    DATASET_KEYS,
    build_insert_sql,
    build_validation_sql,
)

PIPELINE_NAME = "wholesale_procurement"
LOADED_BATCHES = f"{DATABASE}.OPS.LOADED_BATCHES"
ACTIVE_BATCH = f"{DATABASE}.OPS.ACTIVE_BATCH"


def load_batch(connection, manifest: dict[str, object]) -> bool:
    batch_id = manifest.get("batch_id")

    if not isinstance(batch_id, str) or re.fullmatch(r"[0-9a-f]{64}", batch_id) is None:
        raise ValueError("Invalid batch ID.")

    if manifest.get("manifest_version") != MANIFEST_VERSION:
        raise ValueError("Unsupported manifest version.")

    files = manifest.get("files")

    if not isinstance(files, dict):
        raise ValueError("Invalid manifest files.")

    expected_counts = {}

    for dataset_name in DATASET_KEYS:
        entry = files.get(dataset_name)

        if not isinstance(entry, dict):
            raise ValueError(f"Missing dataset: {dataset_name}")

        row_count = entry.get("row_count")

        if type(row_count) is not int or row_count < 0:
            raise ValueError(f"Invalid row count: {dataset_name}")

        expected_counts[dataset_name] = row_count

    with connection.cursor() as cursor:
        cursor.execute("ALTER SESSION SET TIMEZONE = 'UTC'")
        cursor.execute("BEGIN TRANSACTION")

        try:
            cursor.execute(
                f"SELECT COUNT(*) FROM {LOADED_BATCHES} WHERE BATCH_ID = ?",
                (batch_id,),
            )

            registered_count = cursor.fetchone()[0]

            if registered_count > 1:
                raise ValueError("Duplicate batch registration.")

            # Reprocessing a registered batch must not change the active snapshot.
            if registered_count == 1:
                cursor.execute("ROLLBACK")
                return False

            for dataset_name, expected_count in expected_counts.items():
                cursor.execute(
                    build_insert_sql(dataset_name, batch_id),
                    (batch_id,),
                )

                cursor.execute(
                    build_validation_sql(dataset_name),
                    (batch_id,),
                )

                row_count, unique_count = cursor.fetchone()

                if row_count != expected_count or unique_count != expected_count:
                    raise ValueError(
                        f"Dataset validation failed: {dataset_name}; "
                        f"expected={expected_count}, "
                        f"rows={row_count}, unique={unique_count}"
                    )

            cursor.execute(
                f"""
                INSERT INTO {LOADED_BATCHES}
                    (BATCH_ID, MANIFEST_VERSION, MANIFEST)
                SELECT
                    COLUMN1::VARCHAR,
                    COLUMN2::NUMBER,
                    PARSE_JSON(COLUMN3)
                FROM VALUES (?, ?, ?)
                """,
                (
                    batch_id,
                    MANIFEST_VERSION,
                    json.dumps(manifest, allow_nan=False),
                ),
            )

            cursor.execute(
                f"""
                MERGE INTO {ACTIVE_BATCH} AS target
                USING (
                    SELECT
                        CAST(? AS VARCHAR) AS PIPELINE_NAME,
                        CAST(? AS VARCHAR) AS BATCH_ID
                ) AS source
                ON target.PIPELINE_NAME = source.PIPELINE_NAME
                WHEN MATCHED THEN UPDATE SET
                    BATCH_ID = source.BATCH_ID,
                    ACTIVATED_AT = CURRENT_TIMESTAMP()::TIMESTAMP_TZ(6)
                WHEN NOT MATCHED THEN INSERT
                    (PIPELINE_NAME, BATCH_ID)
                VALUES
                    (source.PIPELINE_NAME, source.BATCH_ID)
                """,
                (PIPELINE_NAME, batch_id),
            )

            cursor.execute("COMMIT")

        except Exception:
            cursor.execute("ROLLBACK")
            raise

    return True