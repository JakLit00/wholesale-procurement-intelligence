import json
from pathlib import Path

import pandas as pd
import pytest

from wholesale_procurement.storage import batches
from wholesale_procurement.storage.layout import (
    BATCH_FILENAMES,
)
from wholesale_procurement.storage.schemas import (
    DATASET_SCHEMAS,
)


@pytest.fixture
def datasets() -> dict[str, pd.DataFrame]:
    frames = {
        name: pd.DataFrame(columns=schema.names)
        for name, schema in DATASET_SCHEMAS.items()
    }

    frames["publication_versions"] = pd.DataFrame(
        {
            "publication_version_id": ["a" * 64],
            "market_code": ["targpiast"],
            "publication_id": ["targpiast:1411"],
            "content_hash": ["b" * 64],
        }
    )

    return frames


@pytest.fixture
def report() -> dict[str, object]:
    return {
        "validation": {
            "success": True,
        },
        "record_counts": {
            "total": 0,
            "accepted": 0,
            "quarantined": 0,
            "excluded": 0,
        },
    }


def test_publish_complete_batch(
    datasets: dict[str, pd.DataFrame],
    report: dict[str, object],
    tmp_path: Path,
) -> None:
    result = batches.publish_batch(
        datasets,
        report,
        tmp_path,
    )

    assert result.created is True
    assert len(result.batch_id) == 64
    assert result.directory.name == result.batch_id

    expected_files = {
        *BATCH_FILENAMES.values(),
        "manifest.json",
    }

    assert {
        path.name
        for path in result.directory.iterdir()
    } == expected_files

    manifest = json.loads(
        (result.directory / "manifest.json").read_text(
            encoding="utf-8"
        )
    )

    assert manifest["batch_id"] == result.batch_id
    assert manifest["manifest_version"] == 1
    assert len(manifest["files"]) == 6

    for name, entry in manifest["files"].items():
        path = result.directory / entry["filename"]

        assert entry["size_bytes"] == path.stat().st_size
        assert entry["sha256"] == batches.calculate_file_hash(path)

        if name in datasets:
            assert entry["row_count"] == len(datasets[name])

    assert list(
        (tmp_path / "batches").iterdir()
    ) == [result.directory]


def test_repeated_batch_is_reused(
    datasets: dict[str, pd.DataFrame],
    report: dict[str, object],
    tmp_path: Path,
) -> None:
    first = batches.publish_batch(
        datasets,
        report,
        tmp_path,
    )

    original_files = {
        path.name: path.read_bytes()
        for path in first.directory.iterdir()
    }

    repeated = batches.publish_batch(
        dict(reversed(list(datasets.items()))),
        report,
        tmp_path,
    )

    assert repeated.created is False
    assert repeated.batch_id == first.batch_id
    assert repeated.directory == first.directory

    assert {
        path.name: path.read_bytes()
        for path in repeated.directory.iterdir()
    } == original_files

    assert list(
        (tmp_path / "batches").iterdir()
    ) == [first.directory]


@pytest.mark.parametrize(
    "change",
    ["dataset", "report"],
)
def test_changed_content_creates_new_batch(
    datasets: dict[str, pd.DataFrame],
    report: dict[str, object],
    tmp_path: Path,
    change: str,
) -> None:
    first = batches.publish_batch(
        datasets,
        report,
        tmp_path,
    )

    if change == "dataset":
        datasets["publication_versions"] = (
            datasets["publication_versions"].assign(
                content_hash="c" * 64
            )
        )

    else:
        report["additional_information"] = "Updated report"

    second = batches.publish_batch(
        datasets,
        report,
        tmp_path,
    )

    assert second.created is True
    assert second.batch_id != first.batch_id
    assert second.directory != first.directory
    assert first.directory.is_dir()
    assert second.directory.is_dir()

    assert len(
        list((tmp_path / "batches").iterdir())
    ) == 2


@pytest.mark.parametrize(
    "damage",
    ["parquet", "manifest", "extra_file"],
)
def test_reject_damaged_existing_batch(
    datasets: dict[str, pd.DataFrame],
    report: dict[str, object],
    tmp_path: Path,
    damage: str,
) -> None:
    result = batches.publish_batch(
        datasets,
        report,
        tmp_path,
    )

    if damage == "parquet":
        path = (
            result.directory / "publication_versions.parquet"
        )

    elif damage == "manifest":
        path = result.directory / "manifest.json"

    else:
        path = result.directory / "unexpected.txt"

    path.write_bytes(b"corrupted content")

    with pytest.raises(
        ValueError,
        match="Existing batch",
    ):
        batches.publish_batch(
            datasets,
            report,
            tmp_path,
        )

    # Corrupted data must not be silently replaced or removed.
    assert path.read_bytes() == b"corrupted content"

    assert list(
        (tmp_path / "batches").iterdir()
    ) == [result.directory]


def test_failed_write_does_not_publish_batch(
    datasets: dict[str, pd.DataFrame],
    report: dict[str, object],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_writer = batches.write_parquet_dataset

    def failing_writer(
        frame: pd.DataFrame,
        dataset_name: str,
        output_path: Path,
    ) -> Path:
        if dataset_name == "observations":
            raise OSError("Simulated batch write failure.")

        return original_writer(
            frame,
            dataset_name,
            output_path,
        )

    monkeypatch.setattr(
        batches,
        "write_parquet_dataset",
        failing_writer,
    )

    with pytest.raises(
        OSError,
        match="Simulated batch write failure",
    ):
        batches.publish_batch(
            datasets,
            report,
            tmp_path,
        )

    assert not list(
        (tmp_path / "batches").iterdir()
    )


def test_reject_missing_dataset(
    datasets: dict[str, pd.DataFrame],
    report: dict[str, object],
    tmp_path: Path,
) -> None:
    datasets.pop("quarantine")

    with pytest.raises(
        ValueError,
        match="Invalid batch dataset collection",
    ):
        batches.publish_batch(
            datasets,
            report,
            tmp_path,
        )

    assert not list(tmp_path.iterdir())