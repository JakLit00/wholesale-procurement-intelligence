import hashlib
import sys
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import pytest

from scripts import run_pipeline
from wholesale_procurement import execution
from wholesale_procurement.extraction import archive
from wholesale_procurement.standardization.reference_data import (
    load_reference_data,
)
from wholesale_procurement.standardization.source_records import (
    COMMON_COLUMNS,
)

MARKETS = (
    "zjazdowa",
    "wgro",
    "elizowka",
    "targpiast",
)

FIRST_SNAPSHOT = "20261130T100000000000Z.html"
SECOND_SNAPSHOT = "20261201T100000000000Z.html"


def create_snapshot(
    raw_directory: Path,
    market_code: str,
    filename: str,
) -> Path:
    directory = raw_directory / market_code

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    path = directory / filename

    path.write_text(
        "<html></html>",
        encoding="utf-8",
    )

    return path


@pytest.fixture
def local_environment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Path:
    reference = load_reference_data()

    raw_directory = tmp_path / "data" / "raw"

    for market_code in MARKETS:
        create_snapshot(
            raw_directory,
            market_code,
            FIRST_SNAPSHOT,
        )

    def read_test_snapshot(
        market_code: str,
        path: Path,
    ) -> pd.DataFrame:
        extracted_at = datetime.strptime(
            path.stem,
            "%Y%m%dT%H%M%S%fZ",
        ).replace(tzinfo=UTC)

        publication_date = date(2026, 11, 30)

        # Only Zjazdowa publishes new data during the simulated second run.
        if (
            market_code == "zjazdowa"
            and path.name == SECOND_SNAPSHOT
        ):
            publication_date = date(2026, 12, 1)

        if market_code == "targpiast":
            publication_id = "targpiast:1411"
            publication_time = time(8, 30)
        else:
            publication_id = (
                f"{market_code}:{publication_date.isoformat()}"
            )

            publication_time = None

        mapping = reference.product_mapping

        candidates = mapping.loc[
            mapping["market_code"].eq(market_code)
            & mapping["mapping_status"].eq("mapped")
        ]

        product = candidates.iloc[0].to_dict()

        content_hash = hashlib.sha256(
            publication_id.encode("utf-8")
        ).hexdigest()

        row = {
            "market_code": market_code,
            "source_url": f"https://example.invalid/{market_code}",
            "publication_id": publication_id,
            "publication_date": publication_date,
            "publication_time": publication_time,
            "extracted_at": extracted_at,
            "content_hash": content_hash,
            "category_raw": product["category_raw"],
            "product_name_raw": product["product_name_raw"],
            "origin_raw": product["origin_raw"],
            "packaging_raw": product["packaging_raw"],
            "price_range_raw": (
                "2,00 - 3,00"
                if market_code == "targpiast"
                else None
            ),
            "min_price_raw": "2,00",
            "max_price_raw": "3,00",
            "source_snapshot": path.as_posix(),
        }

        rows = [row]

        if market_code == "targpiast":
            # Include an invalid price range to exercise quarantine storage.
            rows.append(
                row | {
                    "price_range_raw": "5,00 - 4,00",
                    "min_price_raw": "5,00",
                    "max_price_raw": "4,00",
                }
            )

        frame = pd.DataFrame(rows)[COMMON_COLUMNS]

        temporal_columns = {
            "publication_date",
            "publication_time",
            "extracted_at",
        }

        return frame.astype(
            {
                column: "string"
                for column in COMMON_COLUMNS
                if column not in temporal_columns
            }
        )

    def unexpected_extraction(*args, **kwargs):
        pytest.fail("Unexpected network extraction.")

    monkeypatch.setattr(
        archive,
        "read_snapshot",
        read_test_snapshot,
    )

    monkeypatch.setattr(
        execution,
        "capture_http_market",
        unexpected_extraction,
    )

    monkeypatch.setattr(
        execution,
        "capture_targpiast",
        unexpected_extraction,
    )

    monkeypatch.setattr(
        run_pipeline,
        "load_reference_data",
        lambda: reference,
    )

    monkeypatch.setattr(
        run_pipeline,
        "PROJECT_ROOT",
        tmp_path,
    )

    monkeypatch.chdir(tmp_path)

    monkeypatch.setenv(
        "GX_ANALYTICS_ENABLED",
        "False",
    )

    return tmp_path


def execute_pipeline(
    monkeypatch: pytest.MonkeyPatch,
    *arguments: str,
) -> None:
    monkeypatch.setattr(
        sys,
        "argv",
        ["run_pipeline.py", *arguments],
    )

    run_pipeline.main()


def get_batch_directories(
    project_directory: Path,
) -> set[Path]:
    directory = (
        project_directory
        / "data"
        / "processed"
        / "batches"
    )

    return set(directory.iterdir())


def test_offline_pipeline_is_idempotent(
    local_environment: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    execute_pipeline(
        monkeypatch,
        "--offline",
    )

    first_output = capsys.readouterr().out

    assert "Batch created: True" in first_output

    directories = get_batch_directories(
        local_environment
    )

    assert len(directories) == 1

    batch = next(iter(directories))

    original_files = {
        path.name: path.read_bytes()
        for path in batch.iterdir()
    }

    assert len(original_files) == 7

    assert pq.read_metadata(
        batch / "observations.parquet"
    ).num_rows == 4

    assert pq.read_metadata(
        batch / "quarantine.parquet"
    ).num_rows == 1

    execute_pipeline(
        monkeypatch,
        "--offline",
    )

    second_output = capsys.readouterr().out

    assert "Batch created: False" in second_output

    assert get_batch_directories(
        local_environment
    ) == directories

    assert {
        path.name: path.read_bytes()
        for path in batch.iterdir()
    } == original_files


def test_online_pipeline_detects_new_publication(
    local_environment: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    execute_pipeline(
        monkeypatch,
        "--offline",
    )

    capsys.readouterr()

    previous_batches = get_batch_directories(
        local_environment
    )

    calls: list[str] = []

    def simulated_http_capture(
        market_code: str,
        raw_directory: Path,
    ) -> tuple[Path, pd.DataFrame]:
        calls.append(market_code)

        assert raw_directory == Path("data/raw")

        path = create_snapshot(
            raw_directory,
            market_code,
            SECOND_SNAPSHOT,
        )

        return path, archive.read_snapshot(
            market_code,
            path,
        )

    def simulated_targpiast_capture(
        *,
        start_date: date,
        end_date: date,
        output_directory: Path,
        headless: bool,
        refresh: bool,
    ) -> int:
        calls.append("targpiast")

        assert headless is True
        assert refresh is True
        assert end_date - start_date == timedelta(days=3)
        assert output_directory == Path("data/raw/targpiast")

        create_snapshot(
            output_directory.parent,
            "targpiast",
            SECOND_SNAPSHOT,
        )

        return 1

    monkeypatch.setattr(
        execution,
        "capture_http_market",
        simulated_http_capture,
    )

    monkeypatch.setattr(
        execution,
        "capture_targpiast",
        simulated_targpiast_capture,
    )

    execute_pipeline(
        monkeypatch,
        "--lookback-days",
        "3",
    )

    output = capsys.readouterr().out

    assert calls == list(MARKETS)

    assert "New extraction events: 4" in output
    assert "New publications: 1" in output
    assert "New content versions: 1" in output
    assert "New source observations: 1" in output
    assert "Batch created: True" in output

    current_batches = get_batch_directories(
        local_environment
    )

    assert len(current_batches) == 2

    new_batches = current_batches - previous_batches

    assert len(new_batches) == 1

    batch = next(iter(new_batches))

    assert pq.read_metadata(
        batch / "extraction_events.parquet"
    ).num_rows == 8

    assert pq.read_metadata(
        batch / "publication_versions.parquet"
    ).num_rows == 5

    assert pq.read_metadata(
        batch / "observations.parquet"
    ).num_rows == 5

    assert pq.read_metadata(
        batch / "quarantine.parquet"
    ).num_rows == 1

    observations = pq.read_table(
        batch / "observations.parquet"
    )

    identities = observations[
        "observation_id"
    ].to_pylist()

    assert len(identities) == len(set(identities))


def test_extraction_failure_prevents_batch_publication(
    local_environment: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    execute_pipeline(
        monkeypatch,
        "--offline",
    )

    previous_batches = get_batch_directories(
        local_environment
    )

    calls: list[str] = []

    def failing_http_capture(
        market_code: str,
        raw_directory: Path,
    ) -> tuple[Path, pd.DataFrame]:
        calls.append(market_code)

        if market_code == "zjazdowa":
            path = create_snapshot(
                raw_directory,
                market_code,
                SECOND_SNAPSHOT,
            )

            return path, archive.read_snapshot(
                market_code,
                path,
            )

        raise RuntimeError(
            "Simulated WGRO extraction failure."
        )

    monkeypatch.setattr(
        execution,
        "capture_http_market",
        failing_http_capture,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated WGRO extraction failure",
    ):
        execute_pipeline(monkeypatch)

    assert calls == ["zjazdowa", "wgro"]

    assert get_batch_directories(
        local_environment
    ) == previous_batches

    # Successful raw captures must survive a later extraction failure.
    assert (
        local_environment
        / "data"
        / "raw"
        / "zjazdowa"
        / SECOND_SNAPSHOT
    ).is_file()