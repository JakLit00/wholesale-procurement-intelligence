import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
import pyarrow.parquet as pq

from wholesale_procurement.storage.layout import (
    BATCH_DIRECTORY_NAME,
    BATCH_FILENAMES,
    build_batch_directory,
    build_batch_paths,
)
from wholesale_procurement.storage.parquet import (
    write_parquet_dataset,
)
from wholesale_procurement.storage.quality_reports import (
    write_quality_report,
)
from wholesale_procurement.storage.schemas import DATASET_SCHEMAS

MANIFEST_FILENAME = "manifest.json"
MANIFEST_VERSION = 1


@dataclass(frozen=True)
class BatchPublication:
    batch_id: str
    directory: Path
    created: bool


def calculate_file_hash(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(
            file,
            "sha256",
        ).hexdigest()


def build_batch_manifest(
    batch_directory: Path,
) -> tuple[str, dict[str, object]]:
    paths = build_batch_paths(batch_directory)

    files: dict[str, dict[str, object]] = {}

    for name, path in paths.items():
        if not path.is_file() or path.is_symlink():
            raise ValueError(
                f"Missing or invalid batch file: {path}"
            )

        entry: dict[str, object] = {
            "filename": path.name,
            "size_bytes": path.stat().st_size,
            "sha256": calculate_file_hash(path),
        }

        if name in DATASET_SCHEMAS:
            entry["row_count"] = pq.read_metadata(
                path
            ).num_rows

        files[name] = entry

    manifest: dict[str, object] = {
        "manifest_version": MANIFEST_VERSION,
        "files": files,
    }

    # Derive batch identity from the actual serialized data.
    payload = json.dumps(
        manifest,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )

    batch_id = hashlib.sha256(
        payload.encode("utf-8")
    ).hexdigest()

    manifest["batch_id"] = batch_id

    return batch_id, manifest


def verify_existing_batch(
    batch_directory: Path,
    expected_manifest: dict[str, object],
) -> None:
    if (
        not batch_directory.is_dir()
        or batch_directory.is_symlink()
    ):
        raise ValueError("Existing batch directory is invalid.")

    expected_filenames = {
        *BATCH_FILENAMES.values(),
        MANIFEST_FILENAME,
    }

    entries = list(batch_directory.iterdir())

    if (
        {path.name for path in entries} != expected_filenames
        or any(
            not path.is_file() or path.is_symlink()
            for path in entries
        )
    ):
        raise ValueError("Existing batch file structure mismatch.")

    manifest_path = batch_directory / MANIFEST_FILENAME

    try:
        stored_manifest = json.loads(
            manifest_path.read_text(encoding="utf-8")
        )

        _, actual_manifest = build_batch_manifest(
            batch_directory
        )

    except (OSError, ValueError) as error:
        raise ValueError(
            "Existing batch integrity verification failed."
        ) from error

    if (
        stored_manifest != expected_manifest
        or actual_manifest != expected_manifest
    ):
        raise ValueError("Existing batch manifest mismatch.")


def publish_batch(
    datasets: dict[str, pd.DataFrame],
    report: dict[str, object],
    output_directory: Path,
) -> BatchPublication:
    if set(datasets) != set(DATASET_SCHEMAS):
        raise ValueError("Invalid batch dataset collection.")

    batches_directory = (
        output_directory / BATCH_DIRECTORY_NAME
    )

    batches_directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Stage all files on the same filesystem before publishing the batch.
    with TemporaryDirectory(
        prefix=".batch-",
        dir=batches_directory,
    ) as temporary_directory:
        staged_directory = (
            Path(temporary_directory) / "payload"
        )

        staged_directory.mkdir()

        paths = build_batch_paths(staged_directory)

        for name in DATASET_SCHEMAS:
            write_parquet_dataset(
                frame=datasets[name],
                dataset_name=name,
                output_path=paths[name],
            )

        write_quality_report(
            report,
            paths["quality_report"],
        )

        batch_id, manifest = build_batch_manifest(
            staged_directory
        )

        write_quality_report(
            manifest,
            staged_directory / MANIFEST_FILENAME,
        )

        final_directory = build_batch_directory(
            output_directory,
            batch_id,
        )

        if final_directory.exists() or final_directory.is_symlink():
            verify_existing_batch(
                final_directory,
                manifest,
            )

            return BatchPublication(
                batch_id=batch_id,
                directory=final_directory,
                created=False,
            )

        # A completed batch becomes visible through one directory rename.
        try:
            staged_directory.rename(final_directory)

        except OSError:
            # Another worker may have published the same batch first.
            if not final_directory.exists():
                raise

            verify_existing_batch(
                final_directory,
                manifest,
            )

            return BatchPublication(
                batch_id=batch_id,
                directory=final_directory,
                created=False,
            )

    return BatchPublication(
        batch_id=batch_id,
        directory=final_directory,
        created=True,
    )