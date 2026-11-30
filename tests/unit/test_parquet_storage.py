from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import pytest

from wholesale_procurement.storage import parquet
from wholesale_procurement.storage.schemas import (
    PUBLICATION_VERSION_SCHEMA,
)


@pytest.fixture
def publication_versions() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "publication_version_id": [
                "a" * 64,
                "b" * 64,
            ],
            "market_code": [
                "targpiast",
                "targpiast",
            ],
            "publication_id": [
                "targpiast:1411",
                "targpiast:1410",
            ],
            "content_hash": [
                "c" * 64,
                "d" * 64,
            ],
        },
        index=[5, 10],
    )


def test_write_and_read_parquet(
    publication_versions: pd.DataFrame,
    tmp_path: Path,
) -> None:
    original = publication_versions.copy(deep=True)

    output_path = (
        tmp_path / "versions" / "data.parquet"
    )

    saved_path = parquet.write_parquet_dataset(
        publication_versions,
        "publication_versions",
        output_path,
    )

    assert saved_path == output_path
    assert output_path.is_file()

    loaded = pq.read_table(output_path)

    assert loaded.schema.equals(
        PUBLICATION_VERSION_SCHEMA
    )

    assert loaded.schema.metadata is None
    assert loaded.num_rows == 2
    assert loaded.num_columns == 4

    assert loaded.to_pylist() == (
        publication_versions.to_dict("records")
    )

    metadata = pq.read_metadata(output_path)

    assert (
        metadata.row_group(0).column(0).compression
        == "SNAPPY"
    )

    assert list(output_path.parent.iterdir()) == [
        output_path,
    ]

    pd.testing.assert_frame_equal(
        publication_versions,
        original,
    )


@pytest.mark.parametrize(
    "change",
    ["missing", "extra", "reordered"],
)
def test_reject_column_schema_mismatch(
    publication_versions: pd.DataFrame,
    change: str,
) -> None:
    if change == "missing":
        invalid = publication_versions.drop(
            columns=["content_hash"]
        )

    elif change == "extra":
        invalid = publication_versions.assign(
            unexpected_column="unexpected"
        )

    else:
        invalid = publication_versions.iloc[:, ::-1]

    with pytest.raises(
        ValueError,
        match="Column schema mismatch",
    ):
        parquet.dataframe_to_table(
            invalid,
            "publication_versions",
        )


def test_reject_unknown_dataset(
    publication_versions: pd.DataFrame,
) -> None:
    with pytest.raises(
        ValueError,
        match="Unknown Parquet dataset",
    ):
        parquet.dataframe_to_table(
            publication_versions,
            "unknown_dataset",
        )


def test_reject_null_required_column(
    publication_versions: pd.DataFrame,
) -> None:
    invalid = publication_versions.copy()

    invalid["publication_version_id"] = pd.Series(
        [None, "b" * 64],
        index=invalid.index,
        dtype="string",
    )

    with pytest.raises(
        ValueError,
        match="Null values in required column",
    ):
        parquet.dataframe_to_table(
            invalid,
            "publication_versions",
        )


def test_write_empty_dataset(
    publication_versions: pd.DataFrame,
    tmp_path: Path,
) -> None:
    empty = publication_versions.iloc[:0]

    output_path = tmp_path / "empty.parquet"

    parquet.write_parquet_dataset(
        empty,
        "publication_versions",
        output_path,
    )

    loaded = pq.read_table(output_path)

    assert loaded.num_rows == 0

    assert loaded.schema.equals(
        PUBLICATION_VERSION_SCHEMA
    )


def test_existing_parquet_cannot_be_overwritten(
    publication_versions: pd.DataFrame,
    tmp_path: Path,
) -> None:
    output_path = tmp_path / "data.parquet"

    parquet.write_parquet_dataset(
        publication_versions,
        "publication_versions",
        output_path,
    )

    original_content = output_path.read_bytes()

    changed = publication_versions.assign(
        content_hash="e" * 64
    )

    with pytest.raises(FileExistsError):
        parquet.write_parquet_dataset(
            changed,
            "publication_versions",
            output_path,
        )

    assert output_path.read_bytes() == original_content

    assert list(tmp_path.iterdir()) == [
        output_path,
    ]


def test_write_failure_does_not_publish_file(
    publication_versions: pd.DataFrame,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output_path = tmp_path / "data.parquet"

    def failing_write(*args, **kwargs):
        staged_path = Path(args[1])
        staged_path.write_bytes(b"incomplete parquet")

        raise OSError("Simulated Parquet write failure.")

    monkeypatch.setattr(
        parquet.pq,
        "write_table",
        failing_write,
    )

    with pytest.raises(
        OSError,
        match="Simulated Parquet write failure",
    ):
        parquet.write_parquet_dataset(
            publication_versions,
            "publication_versions",
            output_path,
        )

    assert not output_path.exists()
    assert not list(tmp_path.iterdir())