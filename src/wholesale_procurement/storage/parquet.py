import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from wholesale_procurement.storage.schemas import DATASET_SCHEMAS

PARQUET_COMPRESSION = "snappy"


def dataframe_to_table(
    frame: pd.DataFrame,
    dataset_name: str,
) -> pa.Table:
    if dataset_name not in DATASET_SCHEMAS:
        raise ValueError(f"Unknown Parquet dataset: {dataset_name}")

    schema = DATASET_SCHEMAS[dataset_name]

    if frame.columns.tolist() != schema.names:
        raise ValueError(
            f"Column schema mismatch for dataset: {dataset_name}"
        )

    for field in schema:
        if not field.nullable and frame[field.name].isna().any():
            raise ValueError(
                f"Null values in required column: {field.name}"
            )

    table = pa.Table.from_pandas(
        frame,
        schema=schema,
        preserve_index=False,
        safe=True,
    )

    # Keep the storage schema independent of pandas-specific metadata.
    table = table.replace_schema_metadata(None)

    table.validate(full=True)

    if not table.schema.equals(schema):
        raise ValueError(
            f"Arrow schema mismatch for dataset: {dataset_name}"
        )

    if table.num_rows != len(frame):
        raise ValueError(
            f"Record count mismatch for dataset: {dataset_name}"
        )

    return table


def write_parquet_dataset(
    frame: pd.DataFrame,
    dataset_name: str,
    output_path: Path,
) -> Path:
    table = dataframe_to_table(
        frame,
        dataset_name,
    )

    if output_path.exists():
        raise FileExistsError(
            f"Parquet file already exists: {output_path}"
        )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Stage the file on the same filesystem as its final destination.
    with TemporaryDirectory(
        prefix=".parquet-",
        dir=output_path.parent,
    ) as temporary_directory:
        staged_path = (
            Path(temporary_directory) / "payload.tmp"
        )

        pq.write_table(
            table,
            staged_path,
            compression=PARQUET_COMPRESSION,
        )

        with staged_path.open("r+b") as file:
            os.fsync(file.fileno())

        # Publish the completed file without replacing existing data.
        os.link(staged_path, output_path)

    return output_path