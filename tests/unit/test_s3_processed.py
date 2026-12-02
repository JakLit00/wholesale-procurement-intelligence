import json
from unittest.mock import Mock, call

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from wholesale_procurement.storage import s3_publication
from wholesale_procurement.storage.batches import (
    MANIFEST_FILENAME,
    build_batch_manifest,
)
from wholesale_procurement.storage.layout import (
    build_batch_directory,
    build_batch_paths,
)
from wholesale_procurement.storage.s3_publication import (
    UploadSummary,
    publish_processed_batch,
    validate_processed_batch,
)


@pytest.fixture
def processed_batch(tmp_path):
    output_directory = tmp_path / "processed"
    staged_directory = tmp_path / "staged"

    staged_directory.mkdir()

    paths = build_batch_paths(staged_directory)

    for path in paths.values():
        if path.suffix == ".parquet":
            pq.write_table(
                pa.table({"sample": [1, 2, 3]}),
                path,
            )
        else:
            path.write_text(
                json.dumps({"validation": {"success": True}}),
                encoding="utf-8",
            )

    batch_id, manifest = build_batch_manifest(
        staged_directory
    )

    (staged_directory / MANIFEST_FILENAME).write_text(
        json.dumps(manifest),
        encoding="utf-8",
    )

    batch_directory = build_batch_directory(
        output_directory,
        batch_id,
    )

    batch_directory.parent.mkdir(parents=True)
    staged_directory.rename(batch_directory)

    return output_directory, batch_id


def test_validate_processed_batch(processed_batch):
    output_directory, batch_id = processed_batch

    result = validate_processed_batch(
        output_directory,
        batch_id,
    )

    assert result == build_batch_directory(
        output_directory,
        batch_id,
    )


def test_publish_processed_batch(
    processed_batch,
    monkeypatch,
):
    output_directory, batch_id = processed_batch

    batch_directory = build_batch_directory(
        output_directory,
        batch_id,
    )

    client = Mock()
    uploader = Mock(return_value=True)

    monkeypatch.setattr(
        s3_publication,
        "upload_file",
        uploader,
    )

    result = publish_processed_batch(
        client,
        "test-bucket",
        output_directory,
        batch_id,
    )

    assert result == UploadSummary(
        uploaded=7,
        skipped=0,
    )

    filenames = sorted(
        path.name
        for path in build_batch_paths(
            batch_directory
        ).values()
    )

    filenames.append(MANIFEST_FILENAME)

    assert uploader.call_args_list == [
        call(
            client=client,
            bucket="test-bucket",
            key=f"processed/batches/{batch_id}/{filename}",
            path=batch_directory / filename,
        )
        for filename in filenames
    ]


def test_existing_processed_batch(
    processed_batch,
    monkeypatch,
):
    output_directory, batch_id = processed_batch

    uploader = Mock(return_value=False)

    monkeypatch.setattr(
        s3_publication,
        "upload_file",
        uploader,
    )

    result = publish_processed_batch(
        Mock(),
        "test-bucket",
        output_directory,
        batch_id,
    )

    assert result == UploadSummary(
        uploaded=0,
        skipped=7,
    )

    assert uploader.call_count == 7


def test_corrupted_batch(
    processed_batch,
    monkeypatch,
):
    output_directory, batch_id = processed_batch

    batch_directory = build_batch_directory(
        output_directory,
        batch_id,
    )

    (batch_directory / "quality_report.json").write_text(
        "{}",
        encoding="utf-8",
    )

    uploader = Mock()

    monkeypatch.setattr(
        s3_publication,
        "upload_file",
        uploader,
    )

    with pytest.raises(ValueError):
        publish_processed_batch(
            Mock(),
            "test-bucket",
            output_directory,
            batch_id,
        )

    uploader.assert_not_called()


def test_missing_manifest(
    processed_batch,
    monkeypatch,
):
    output_directory, batch_id = processed_batch

    batch_directory = build_batch_directory(
        output_directory,
        batch_id,
    )

    (batch_directory / MANIFEST_FILENAME).unlink()

    uploader = Mock()

    monkeypatch.setattr(
        s3_publication,
        "upload_file",
        uploader,
    )

    with pytest.raises(ValueError):
        publish_processed_batch(
            Mock(),
            "test-bucket",
            output_directory,
            batch_id,
        )

    uploader.assert_not_called()


def test_invalid_batch_id(tmp_path):
    with pytest.raises(
        ValueError,
        match="Invalid batch ID",
    ):
        validate_processed_batch(
            tmp_path,
            "../invalid",
        )


def test_upload_failure_does_not_publish_manifest(
    processed_batch,
    monkeypatch,
):
    output_directory, batch_id = processed_batch

    uploader = Mock(
        side_effect=[
            True,
            RuntimeError("Upload failed"),
        ]
    )

    monkeypatch.setattr(
        s3_publication,
        "upload_file",
        uploader,
    )

    with pytest.raises(
        RuntimeError,
        match="Upload failed",
    ):
        publish_processed_batch(
            Mock(),
            "test-bucket",
            output_directory,
            batch_id,
        )

    assert uploader.call_count == 2

    assert all(
        not invocation.kwargs["key"].endswith(
            f"/{MANIFEST_FILENAME}"
        )
        for invocation in uploader.call_args_list
    )
