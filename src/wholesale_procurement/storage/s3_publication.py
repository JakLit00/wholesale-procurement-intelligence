
import json
import logging
from dataclasses import dataclass
from pathlib import Path

from wholesale_procurement.storage.batches import (
    MANIFEST_FILENAME,
    verify_existing_batch,
)
from wholesale_procurement.storage.layout import (
    BATCH_DIRECTORY_NAME,
    build_batch_directory,
    build_batch_paths,
)
from wholesale_procurement.storage.s3 import upload_file

logger = logging.getLogger(__name__)

RAW_MARKETS = frozenset({
    "elizowka",
    "targpiast",
    "wgro",
    "zjazdowa",
})

RAW_EXTENSIONS = frozenset({".html", ".json"})


@dataclass(frozen=True)
class UploadSummary:
    uploaded: int
    skipped: int

    @property
    def total(self) -> int:
        return self.uploaded + self.skipped


def collect_raw_files(
    raw_directory: Path,
) -> list[Path]:
    if (
        not raw_directory.is_dir()
        or raw_directory.is_symlink()
    ):
        raise ValueError("Invalid raw directory.")

    files = []

    for path in sorted(raw_directory.rglob("*")):
        if path.is_symlink():
            raise ValueError(
                f"Symbolic links are not allowed: {path}"
            )

        if path.is_dir():
            continue

        relative_path = path.relative_to(raw_directory)

        if (
            not path.is_file()
            or len(relative_path.parts) != 2
            or relative_path.parts[0] not in RAW_MARKETS
            or path.suffix.lower() not in RAW_EXTENSIONS
        ):
            raise ValueError(
                f"Invalid raw archive file: {path}"
            )

        files.append(path)

    return files


def publish_raw_archive(
    client,
    bucket: str,
    raw_directory: Path,
) -> UploadSummary:
    files = collect_raw_files(raw_directory)

    uploaded = 0
    skipped = 0

    for path in files:
        relative_path = path.relative_to(raw_directory)
        key = f"raw/{relative_path.as_posix()}"

        if upload_file(
            client=client,
            bucket=bucket,
            key=key,
            path=path,
        ):
            uploaded += 1
        else:
            skipped += 1

    logger.info(
        "Raw publication completed: uploaded=%d, skipped=%d",
        uploaded,
        skipped,
    )

    return UploadSummary(
        uploaded=uploaded,
        skipped=skipped,
    )

def validate_processed_batch(
    output_directory: Path,
    batch_id: str,
) -> Path:
    batch_directory = build_batch_directory(
        output_directory,
        batch_id,
    )

    manifest_path = batch_directory / MANIFEST_FILENAME

    if (
        not batch_directory.is_dir()
        or batch_directory.is_symlink()
        or not manifest_path.is_file()
        or manifest_path.is_symlink()
    ):
        raise ValueError("Invalid processed batch directory.")

    manifest = json.loads(
        manifest_path.read_text(encoding="utf-8")
    )

    if (
        not isinstance(manifest, dict)
        or manifest.get("batch_id") != batch_id
    ):
        raise ValueError("Batch ID does not match manifest.")

    verify_existing_batch(
        batch_directory,
        manifest,
    )

    return batch_directory

def publish_processed_batch(
    client,
    bucket: str,
    output_directory: Path,
    batch_id: str,
) -> UploadSummary:
    batch_directory = validate_processed_batch(
        output_directory,
        batch_id,
    )

    paths = sorted(
        build_batch_paths(batch_directory).values()
    )

    # Publish the manifest only after all batch files are available.
    paths.append(
        batch_directory / MANIFEST_FILENAME
    )

    uploaded = 0
    skipped = 0

    for path in paths:
        key = (
            f"processed/{BATCH_DIRECTORY_NAME}/"
            f"{batch_id}/{path.name}"
        )

        if upload_file(
            client=client,
            bucket=bucket,
            key=key,
            path=path,
        ):
            uploaded += 1
        else:
            skipped += 1

    logger.info(
        "Processed publication completed: "
        "batch_id=%s, uploaded=%d, skipped=%d",
        batch_id,
        uploaded,
        skipped,
    )

    return UploadSummary(
        uploaded=uploaded,
        skipped=skipped,
    )
