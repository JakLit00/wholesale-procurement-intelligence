from datetime import UTC, datetime
from pathlib import Path

import pytest

from wholesale_procurement.extraction import targpiast_browser as browser

FIXTURE_PATH = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "targpiast_sample.html"
)

EXTRACTED_AT = datetime(2026, 11, 30, 15, 30, tzinfo=UTC)
PUBLICATION_ID = "1411"
PUBLICATION_DATETIME = "2026-11-27 08:32:36"

SNAPSHOT_TIMESTAMP = EXTRACTED_AT.strftime(
    "%Y%m%dT%H%M%S%fZ"
)


@pytest.fixture
def sample_html() -> bytes:
    return FIXTURE_PATH.read_bytes()


def save_test_snapshot(
    sample_html: bytes,
    output_directory: Path,
) -> Path:
    return browser.save_snapshot(
        html=sample_html,
        extracted_at=EXTRACTED_AT,
        source_publication_id=PUBLICATION_ID,
        publication_datetime_raw=PUBLICATION_DATETIME,
        output_directory=output_directory,
    )


def test_metadata_is_published_before_html(
    sample_html: bytes,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_link = browser.os.link
    published_suffixes: list[str] = []

    def observe_link(
        source: Path,
        destination: Path,
    ) -> None:
        original_link(source, destination)

        published_suffixes.append(destination.suffix)

        if destination.suffix == ".json":
            # Readers must not discover HTML before metadata is available.
            assert not list(tmp_path.glob("*.html"))

        if destination.suffix == ".html":
            assert destination.with_suffix(".json").is_file()

    monkeypatch.setattr(
        browser.os,
        "link",
        observe_link,
    )

    html_path = save_test_snapshot(
        sample_html,
        tmp_path,
    )

    assert published_suffixes == [".json", ".html"]

    assert set(tmp_path.iterdir()) == {
        html_path,
        html_path.with_suffix(".json"),
    }

    assert html_path.read_bytes() == sample_html
    assert browser.load_snapshot(html_path).shape == (5, 14)


@pytest.mark.parametrize(
    "existing_suffix",
    [".html", ".json"],
)
def test_preserves_existing_snapshot_files(
    sample_html: bytes,
    tmp_path: Path,
    existing_suffix: str,
) -> None:
    existing_path = (
        tmp_path
        / f"{SNAPSHOT_TIMESTAMP}{existing_suffix}"
    )

    original_content = b"existing snapshot content"
    existing_path.write_bytes(original_content)

    with pytest.raises(FileExistsError):
        save_test_snapshot(
            sample_html,
            tmp_path,
        )

    # A previous incomplete snapshot must not be overwritten or deleted.
    assert existing_path.read_bytes() == original_content
    assert list(tmp_path.iterdir()) == [existing_path]


@pytest.mark.parametrize(
    "failed_suffix",
    [".json", ".html"],
)
def test_publication_failure_cleans_staged_files(
    sample_html: bytes,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failed_suffix: str,
) -> None:
    original_link = browser.os.link

    def failing_link(
        source: Path,
        destination: Path,
    ) -> None:
        if destination.suffix == failed_suffix:
            raise OSError("Simulated publication failure.")

        original_link(source, destination)

    monkeypatch.setattr(
        browser.os,
        "link",
        failing_link,
    )

    with pytest.raises(
        OSError,
        match="Simulated publication failure",
    ):
        save_test_snapshot(
            sample_html,
            tmp_path,
        )

    assert not list(tmp_path.iterdir())

    monkeypatch.setattr(
        browser.os,
        "link",
        original_link,
    )

    # The same extraction can be retried after a recoverable failure.
    html_path = save_test_snapshot(
        sample_html,
        tmp_path,
    )

    assert browser.load_snapshot(html_path).shape == (5, 14)


def test_staging_failure_does_not_publish_snapshot(
    sample_html: bytes,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_fsync = browser.os.fsync
    sync_calls = 0

    def failing_fsync(file_descriptor: int) -> None:
        nonlocal sync_calls

        sync_calls += 1

        if sync_calls == 2:
            raise OSError("Simulated staging failure.")

        original_fsync(file_descriptor)

    monkeypatch.setattr(
        browser.os,
        "fsync",
        failing_fsync,
    )

    with pytest.raises(
        OSError,
        match="Simulated staging failure",
    ):
        save_test_snapshot(
            sample_html,
            tmp_path,
        )

    assert sync_calls == 2
    assert not list(tmp_path.iterdir())