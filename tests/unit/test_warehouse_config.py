import pytest

from wholesale_procurement.warehouse.config import (
    SnowflakeSettings,
    load_snowflake_settings,
)


def test_default_settings():
    settings = load_snowflake_settings({})

    assert settings == SnowflakeSettings(
        enabled=False,
        account="",
    )


def test_enabled_settings():
    settings = load_snowflake_settings({
        "SNOWFLAKE_ENABLED": "true",
        "SNOWFLAKE_ACCOUNT": "test-account",
    })

    assert settings == SnowflakeSettings(
        enabled=True,
        account="test-account",
    )


def test_normalize_settings():
    settings = load_snowflake_settings({
        "SNOWFLAKE_ENABLED": " TRUE ",
        "SNOWFLAKE_ACCOUNT": " test-account ",
    })

    assert settings.enabled is True
    assert settings.account == "test-account"


@pytest.mark.parametrize("value", ["yes", "1", "invalid", ""])
def test_reject_invalid_enabled_value(value):
    with pytest.raises(ValueError, match="SNOWFLAKE_ENABLED"):
        load_snowflake_settings({
            "SNOWFLAKE_ENABLED": value,
        })


@pytest.mark.parametrize("account", ["", " ", "   "])
def test_require_account_when_enabled(account):
    with pytest.raises(ValueError, match="SNOWFLAKE_ACCOUNT"):
        load_snowflake_settings({
            "SNOWFLAKE_ENABLED": "true",
            "SNOWFLAKE_ACCOUNT": account,
        })


def test_disabled_with_account():
    settings = load_snowflake_settings({
        "SNOWFLAKE_ENABLED": "false",
        "SNOWFLAKE_ACCOUNT": "test-account",
    })

    assert settings.enabled is False
    assert settings.account == "test-account"


def test_load_from_environment(monkeypatch):
    monkeypatch.setenv("SNOWFLAKE_ENABLED", "true")
    monkeypatch.setenv("SNOWFLAKE_ACCOUNT", "test-account")

    settings = load_snowflake_settings()

    assert settings.enabled is True
    assert settings.account == "test-account"