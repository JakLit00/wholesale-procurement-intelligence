from unittest.mock import MagicMock, Mock

import pytest

from wholesale_procurement.warehouse import connection


def test_create_snowflake_connection(monkeypatch):
    database = MagicMock()
    connect = Mock(return_value=database)

    monkeypatch.setattr(
        connection.snowflake.connector,
        "connect",
        connect,
    )

    result = connection.create_snowflake_connection(" test-account ")

    assert result is database

    connect.assert_called_once_with(
        account="test-account",
        user="WHOLESALE_PIPELINE_SERVICE",
        authenticator="WORKLOAD_IDENTITY",
        workload_identity_provider="AWS",
        role="WHOLESALE_LOADER",
        warehouse="WHOLESALE_WH",
        database="WHOLESALE_PROCUREMENT",
        schema="LANDING",
        paramstyle="qmark",
        autocommit=True,
        login_timeout=60,
    )

    cursor = database.cursor.return_value.__enter__.return_value
    cursor.execute.assert_called_once_with("USE SECONDARY ROLES NONE")

    database.close.assert_not_called()


@pytest.mark.parametrize("account", ["", " ", "   "])
def test_reject_empty_account(monkeypatch, account):
    connect = Mock()

    monkeypatch.setattr(
        connection.snowflake.connector,
        "connect",
        connect,
    )

    with pytest.raises(ValueError, match="account identifier is required"):
        connection.create_snowflake_connection(account)

    connect.assert_not_called()


def test_connection_failure(monkeypatch):
    connect = Mock(
        side_effect=RuntimeError("Authentication failed")
    )

    monkeypatch.setattr(
        connection.snowflake.connector,
        "connect",
        connect,
    )

    with pytest.raises(RuntimeError, match="Authentication failed"):
        connection.create_snowflake_connection("test-account")


def test_close_connection_on_session_failure(monkeypatch):
    database = MagicMock()
    cursor = database.cursor.return_value.__enter__.return_value
    cursor.execute.side_effect = RuntimeError("Session configuration failed")

    monkeypatch.setattr(
        connection.snowflake.connector,
        "connect",
        Mock(return_value=database),
    )

    with pytest.raises(RuntimeError, match="Session configuration failed"):
        connection.create_snowflake_connection("test-account")

    database.close.assert_called_once()