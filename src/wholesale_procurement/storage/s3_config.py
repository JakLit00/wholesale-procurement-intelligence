import os
from collections.abc import Mapping
from dataclasses import dataclass

DEFAULT_AWS_REGION = "eu-north-1"


@dataclass(frozen=True)
class S3Settings:
    enabled: bool
    region: str
    bucket: str


def load_s3_settings(
    environment: Mapping[str, str] | None = None,
) -> S3Settings:
    if environment is None:
        environment = os.environ

    enabled_value = environment.get(
        "S3_UPLOAD_ENABLED",
        "false",
    ).strip().lower()

    if enabled_value not in ("true", "false"):
        raise ValueError(
            "S3_UPLOAD_ENABLED must be true or false."
        )

    enabled = enabled_value == "true"

    region = environment.get(
        "AWS_DEFAULT_REGION",
        DEFAULT_AWS_REGION,
    ).strip()

    bucket = environment.get(
        "S3_BUCKET_NAME",
        "",
    ).strip()

    if enabled:
        if not bucket:
            raise ValueError(
                "S3_BUCKET_NAME is required when S3 upload is enabled."
            )

        if not region:
            raise ValueError(
                "AWS_DEFAULT_REGION must not be empty."
            )

    return S3Settings(
        enabled=enabled,
        region=region,
        bucket=bucket,
    )
