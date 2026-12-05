import os
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class DbtSettings:
    enabled: bool


def load_dbt_settings(
    environment: Mapping[str, str] | None = None,
) -> DbtSettings:
    if environment is None:
        environment = os.environ

    enabled_value = environment.get(
        "DBT_ENABLED",
        "false",
    ).strip().lower()

    if enabled_value not in ("true", "false"):
        raise ValueError(
            "DBT_ENABLED must be true or false."
        )

    return DbtSettings(
        enabled=enabled_value == "true",
    )