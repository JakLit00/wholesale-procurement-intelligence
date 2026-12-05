import logging
import os
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)


def run_dbt_build(
    project_directory: Path,
    account: str,
) -> None:
    environment = os.environ.copy()
    environment["SNOWFLAKE_ACCOUNT"] = account
    environment["DBT_SEND_ANONYMOUS_USAGE_STATS"] = "false"

    command = [
        "dbt",
        "build",
        "--project-dir",
        ".",
        "--profiles-dir",
        ".",
        "--target",
        "prod",
        "--exclude",
        "test_type:unit",
    ]

    result = subprocess.run(
        command,
        cwd=project_directory,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=900,
        check=False,
    )

    if result.stdout:
        logger.info("dbt output:\n%s", result.stdout.rstrip())

    if result.stderr:
        logger.warning("dbt stderr:\n%s", result.stderr.rstrip())

    # Preserve diagnostic output before propagating a failed build.
    result.check_returncode()