from unittest.mock import patch

import pytest

from wholesale_procurement.execution import transform_snowflake_data

RUNNER_PATH = "wholesale_procurement.execution.run_dbt_build"


def test_transform_snowflake_data_disabled(monkeypatch, tmp_path):
    monkeypatch.setenv("DBT_ENABLED", "false")
    monkeypatch.setenv("SNOWFLAKE_ENABLED", "false")

    with patch(RUNNER_PATH) as mock_runner:
        result = transform_snowflake_data(tmp_path)

    mock_runner.assert_not_called()

    assert result == {
        "dbt_enabled": False,
        "dbt_build_completed": False,
    }


def test_transform_requires_snowflake(monkeypatch, tmp_path):
    monkeypatch.setenv("DBT_ENABLED", "true")
    monkeypatch.setenv("SNOWFLAKE_ENABLED", "false")

    with patch(RUNNER_PATH) as mock_runner:
        with pytest.raises(
            ValueError,
            match="dbt transformation requires Snowflake loading",
        ):
            transform_snowflake_data(tmp_path)

    mock_runner.assert_not_called()


def test_transform_snowflake_data_success(monkeypatch, tmp_path):
    monkeypatch.setenv("DBT_ENABLED", "true")
    monkeypatch.setenv("SNOWFLAKE_ENABLED", "true")
    monkeypatch.setenv("SNOWFLAKE_ACCOUNT", "test_account")

    with patch(RUNNER_PATH) as mock_runner:
        result = transform_snowflake_data(tmp_path)

    mock_runner.assert_called_once_with(
        project_directory=tmp_path,
        account="test_account",
    )

    assert result == {
        "dbt_enabled": True,
        "dbt_build_completed": True,
    }


def test_transform_propagates_build_failure(monkeypatch, tmp_path):
    monkeypatch.setenv("DBT_ENABLED", "true")
    monkeypatch.setenv("SNOWFLAKE_ENABLED", "true")
    monkeypatch.setenv("SNOWFLAKE_ACCOUNT", "test_account")

    with patch(RUNNER_PATH) as mock_runner:
        mock_runner.side_effect = RuntimeError("dbt build failed")

        with pytest.raises(RuntimeError, match="dbt build failed"):
            transform_snowflake_data(tmp_path)