import re
from pathlib import Path

from wholesale_procurement.storage.schemas import DATASET_SCHEMAS

PROCESSED_DIRECTORY = Path("data/processed")

BATCH_DIRECTORY_NAME = "batches"

BATCH_FILENAMES = {
    **{
        dataset_name: f"{dataset_name}.parquet"
        for dataset_name in DATASET_SCHEMAS
    },
    "quality_report": "quality_report.json",
}


def build_batch_directory(
    output_directory: Path,
    batch_id: str,
) -> Path:
    # Batch identifiers must be safe and portable across local and S3 storage.
    if (
        not isinstance(batch_id, str)
        or re.fullmatch(r"[a-f0-9]{64}", batch_id) is None
    ):
        raise ValueError("Invalid batch ID.")

    return (
        output_directory
        / BATCH_DIRECTORY_NAME
        / batch_id
    )


def build_batch_paths(
    batch_directory: Path,
) -> dict[str, Path]:
    return {
        dataset_name: batch_directory / filename
        for dataset_name, filename in BATCH_FILENAMES.items()
    }