from pathlib import Path

import pytest

from wholesale_procurement.storage.layout import (
    build_batch_directory,
    build_batch_paths,
)


def test_build_batch_directory(
    tmp_path: Path,
) -> None:
    batch_id = "a" * 64

    result = build_batch_directory(
        tmp_path,
        batch_id,
    )

    assert result == (
        tmp_path / "batches" / batch_id
    )

    assert not result.exists()


@pytest.mark.parametrize(
    "batch_id",
    [
        "",
        "a" * 63,
        "g" * 64,
        "A" * 64,
        "../external_directory",
        "C:/external_directory",
    ],
)
def test_reject_invalid_batch_id(
    tmp_path: Path,
    batch_id: str,
) -> None:
    with pytest.raises(
        ValueError,
        match="Invalid batch ID",
    ):
        build_batch_directory(
            tmp_path,
            batch_id,
        )


def test_build_batch_paths(
    tmp_path: Path,
) -> None:
    batch_directory = build_batch_directory(
        tmp_path,
        "a" * 64,
    )

    paths = build_batch_paths(
        batch_directory,
    )

    assert paths == {
        "extraction_events": (
            batch_directory / "extraction_events.parquet"
        ),
        "publication_versions": (
            batch_directory / "publication_versions.parquet"
        ),
        "metadata_revisions": (
            batch_directory / "metadata_revisions.parquet"
        ),
        "observations": (
            batch_directory / "observations.parquet"
        ),
        "quarantine": (
            batch_directory / "quarantine.parquet"
        ),
        "quality_report": (
            batch_directory / "quality_report.json"
        ),
    }

    assert not batch_directory.exists()


def test_batches_have_separate_paths(
    tmp_path: Path,
) -> None:
    first = build_batch_paths(
        build_batch_directory(
            tmp_path,
            "a" * 64,
        )
    )

    second = build_batch_paths(
        build_batch_directory(
            tmp_path,
            "b" * 64,
        )
    )

    assert set(first.values()).isdisjoint(
        second.values()
    )

    assert not list(tmp_path.iterdir())