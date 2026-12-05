import pytest

from wholesale_procurement.warehouse.dbt_config import (
    load_dbt_settings,
)


def test_dbt_disabled_by_default():
    settings = load_dbt_settings({})

    assert settings.enabled is False


@pytest.mark.parametrize("value", ["true", "TRUE", " true "])
def test_dbt_enabled(value):
    settings = load_dbt_settings({"DBT_ENABLED": value})

    assert settings.enabled is True


@pytest.mark.parametrize("value", ["false", "FALSE", " false "])
def test_dbt_disabled(value):
    settings = load_dbt_settings({"DBT_ENABLED": value})

    assert settings.enabled is False


@pytest.mark.parametrize("value", ["", "yes", "1", "invalid"])
def test_invalid_dbt_enabled_value(value):
    with pytest.raises(
        ValueError,
        match="DBT_ENABLED must be true or false",
    ):
        load_dbt_settings({"DBT_ENABLED": value})