import os
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class SnowflakeSettings:
    enabled: bool
    account: str


def load_snowflake_settings(
    environment: Mapping[str, str] | None = None,
) -> SnowflakeSettings:
    if environment is None:
        environment = os.environ

    enabled_value = environment.get(
        "SNOWFLAKE_ENABLED",
        "false",
    ).strip().lower()

    if enabled_value not in ("true", "false"):
        raise ValueError(
            "SNOWFLAKE_ENABLED must be true or false."
        )

    enabled = enabled_value == "true"

    account = environment.get(
        "SNOWFLAKE_ACCOUNT",
        "",
    ).strip()

    if enabled and not account:
        raise ValueError(
            "SNOWFLAKE_ACCOUNT is required when Snowflake loading is enabled."
        )

    return SnowflakeSettings(
        enabled=enabled,
        account=account,
    )