import subprocess
from unittest.mock import patch

import pytest

from wholesale_procurement.warehouse.dbt_runner import run_dbt_build

RUNNER_MODULE = "wholesale_procurement.warehouse.dbt_runner"


def test_run_dbt_build(tmp_path):
    with patch(f"{RUNNER_MODULE}.subprocess.run") as mock_run:
        mock_run.return_value = subprocess.CompletedProcess(
            args=["dbt"],
            returncode=0,
            stdout="Build completed.",
            stderr="",
        )

        run_dbt_build(tmp_path, "test_account")

    mock_run.assert_called_once()

    args, kwargs = mock_run.call_args

    assert args[0] == [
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
    assert kwargs["cwd"] == tmp_path
    assert kwargs["env"]["SNOWFLAKE_ACCOUNT"] == "test_account"
    assert kwargs["env"]["DBT_SEND_ANONYMOUS_USAGE_STATS"] == "false"
    assert kwargs["timeout"] == 900
    assert kwargs["capture_output"] is True


def test_run_dbt_build_failure(tmp_path):
    with patch(f"{RUNNER_MODULE}.subprocess.run") as mock_run:
        mock_run.return_value = subprocess.CompletedProcess(
            args=["dbt"],
            returncode=1,
            stdout="Build failed.",
            stderr="Database error.",
        )

        with pytest.raises(subprocess.CalledProcessError) as error:
            run_dbt_build(tmp_path, "test_account")

    assert error.value.returncode == 1


def test_run_dbt_build_timeout(tmp_path):
    with patch(f"{RUNNER_MODULE}.subprocess.run") as mock_run:
        mock_run.side_effect = subprocess.TimeoutExpired(
            cmd=["dbt"],
            timeout=900,
        )

        with pytest.raises(subprocess.TimeoutExpired):
            run_dbt_build(tmp_path, "test_account")


def test_run_dbt_build_missing_executable(tmp_path):
    with patch(f"{RUNNER_MODULE}.subprocess.run") as mock_run:
        mock_run.side_effect = FileNotFoundError("dbt")

        with pytest.raises(FileNotFoundError):
            run_dbt_build(tmp_path, "test_account")