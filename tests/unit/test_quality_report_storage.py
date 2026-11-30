import json
from pathlib import Path

import pytest

from wholesale_procurement.storage import quality_reports


@pytest.fixture
def report() -> dict[str, object]:
    return {
        "validation": {
            "success": True,
        },
        "record_counts": {
            "total": 10,
            "accepted": 8,
            "quarantined": 1,
            "excluded": 1,
        },
        "quarantine_reasons": {
            "invalid_price": 1,
        },
        "market_name": "Wrocław",
    }


def test_write_and_read_quality_report(
    report: dict[str, object],
    tmp_path: Path,
) -> None:
    output_path = (
        tmp_path / "reports" / "quality.json"
    )

    saved_path = quality_reports.write_quality_report(
        report,
        output_path,
    )

    assert saved_path == output_path
    assert output_path.is_file()

    content = output_path.read_text(
        encoding="utf-8"
    )

    assert json.loads(content) == report
    assert "Wrocław" in content

    assert list(output_path.parent.iterdir()) == [
        output_path,
    ]


def test_quality_report_serialization_is_deterministic(
    report: dict[str, object],
    tmp_path: Path,
) -> None:
    first_path = tmp_path / "first.json"
    second_path = tmp_path / "second.json"

    reordered = dict(
        reversed(list(report.items()))
    )

    quality_reports.write_quality_report(
        report,
        first_path,
    )

    quality_reports.write_quality_report(
        reordered,
        second_path,
    )

    assert first_path.read_bytes() == (
        second_path.read_bytes()
    )


@pytest.mark.parametrize(
    "value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_reject_non_finite_json_values(
    value: float,
    tmp_path: Path,
) -> None:
    output_path = tmp_path / "quality.json"

    report: dict[str, object] = {
        "invalid_value": value,
    }

    with pytest.raises(ValueError):
        quality_reports.write_quality_report(
            report,
            output_path,
        )

    assert not output_path.exists()
    assert not list(tmp_path.iterdir())


def test_existing_report_cannot_be_overwritten(
    report: dict[str, object],
    tmp_path: Path,
) -> None:
    output_path = tmp_path / "quality.json"

    quality_reports.write_quality_report(
        report,
        output_path,
    )

    original_content = output_path.read_bytes()

    changed: dict[str, object] = {
        "validation": {
            "success": False,
        }
    }

    with pytest.raises(FileExistsError):
        quality_reports.write_quality_report(
            changed,
            output_path,
        )

    assert output_path.read_bytes() == original_content

    assert list(tmp_path.iterdir()) == [
        output_path,
    ]


def test_publication_failure_does_not_leave_report(
    report: dict[str, object],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output_path = tmp_path / "quality.json"

    def failing_link(*args, **kwargs):
        raise OSError("Simulated report publication failure.")

    monkeypatch.setattr(
        quality_reports.os,
        "link",
        failing_link,
    )

    with pytest.raises(
        OSError,
        match="Simulated report publication failure",
    ):
        quality_reports.write_quality_report(
            report,
            output_path,
        )

    assert not output_path.exists()
    assert not list(tmp_path.iterdir())