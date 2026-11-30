import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory


def write_quality_report(
    report: dict[str, object],
    output_path: Path,
) -> Path:
    payload = json.dumps(
        report,
        indent=2,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
    ) + "\n"

    if output_path.exists():
        raise FileExistsError(
            f"Quality report already exists: {output_path}"
        )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Stage the report before publishing it without overwriting existing files.
    with TemporaryDirectory(
        prefix=".quality-",
        dir=output_path.parent,
    ) as temporary_directory:
        staged_path = (
            Path(temporary_directory) / "report.tmp"
        )

        with staged_path.open("xb") as file:
            file.write(payload.encode("utf-8"))
            file.flush()
            os.fsync(file.fileno())

        os.link(staged_path, output_path)

    return output_path