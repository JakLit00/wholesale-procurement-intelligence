
import base64
import hashlib
import logging
from contextlib import closing
from pathlib import Path
from time import sleep

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from wholesale_procurement.storage.batches import calculate_file_hash

logger = logging.getLogger(__name__)

MAX_CONFLICT_ATTEMPTS = 3
READ_CHUNK_SIZE = 1024 * 1024


class S3IntegrityError(RuntimeError):
    pass


def create_s3_client(region: str):
    return boto3.client(
        "s3",
        region_name=region,
        config=Config(
            connect_timeout=10,
            read_timeout=60,
            retries={
                "mode": "standard",
                "total_max_attempts": 4,
            },
        ),
    )


def verify_existing_object(
    client,
    bucket: str,
    key: str,
    expected_hash: str,
    expected_size: int,
) -> None:
    response = client.get_object(
        Bucket=bucket,
        Key=key,
    )

    digest = hashlib.sha256()
    size = 0

    with closing(response["Body"]) as body:
        for chunk in body.iter_chunks(
            chunk_size=READ_CHUNK_SIZE
        ):
            digest.update(chunk)
            size += len(chunk)

    if (
        digest.hexdigest() != expected_hash
        or size != expected_size
    ):
        raise S3IntegrityError(
            f"Existing S3 object does not match local file: {key}"
        )


def upload_file(
    client,
    bucket: str,
    key: str,
    path: Path,
) -> bool:
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Missing or invalid file: {path}")

    if (
        not key.startswith(("raw/", "processed/"))
        or "\\" in key
        or any(
            part in ("", ".", "..")
            for part in key.split("/")
        )
    ):
        raise ValueError(f"Invalid S3 object key: {key}")

    file_hash = calculate_file_hash(path)
    file_size = path.stat().st_size

    checksum = base64.b64encode(
        bytes.fromhex(file_hash)
    ).decode("ascii")

    for attempt in range(MAX_CONFLICT_ATTEMPTS):
        try:
            with path.open("rb") as file:
                client.put_object(
                    Bucket=bucket,
                    Key=key,
                    Body=file,
                    ContentLength=file_size,
                    ChecksumSHA256=checksum,
                    ServerSideEncryption="AES256",
                    IfNoneMatch="*",
                )

        except ClientError as error:
            status = error.response.get(
                "ResponseMetadata", {}
            ).get("HTTPStatusCode")

            if status == 412:
                verify_existing_object(
                    client=client,
                    bucket=bucket,
                    key=key,
                    expected_hash=file_hash,
                    expected_size=file_size,
                )

                logger.info(
                    "S3 object already exists: %s", key
                )

                return False

            if (
                status == 409
                and attempt < MAX_CONFLICT_ATTEMPTS - 1
            ):
                logger.warning(
                    "S3 write conflict, retrying: %s", key
                )

                sleep(0.5 * (2 ** attempt))
                continue

            raise

        logger.info("Uploaded S3 object: %s", key)
        return True

    raise RuntimeError(f"S3 upload attempts exhausted: {key}")
