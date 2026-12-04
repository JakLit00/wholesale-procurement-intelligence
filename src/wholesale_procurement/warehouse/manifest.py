import json
import re
from pathlib import Path

from wholesale_procurement.storage.batches import MANIFEST_FILENAME
from wholesale_procurement.storage.layout import BATCH_DIRECTORY_NAME
from wholesale_procurement.storage.s3_publication import (
    validate_processed_batch,
)


def load_published_manifest(
    client,
    bucket: str,
    output_directory: Path,
    batch_id: str,
) -> dict[str, object]:
    if re.fullmatch(r"[0-9a-f]{64}", batch_id) is None:
        raise ValueError("Invalid batch ID.")

    batch_directory = validate_processed_batch(
        output_directory=output_directory,
        batch_id=batch_id,
    )

    local_manifest = json.loads(
        (batch_directory / MANIFEST_FILENAME).read_text(
            encoding="utf-8"
        )
    )

    key = (
        f"processed/{BATCH_DIRECTORY_NAME}/"
        f"{batch_id}/{MANIFEST_FILENAME}"
    )

    response = client.get_object(
        Bucket=bucket,
        Key=key,
    )

    body = response["Body"]

    try:
        remote_manifest = json.loads(body.read())
    finally:
        body.close()

    # The remote manifest is the batch publication commit marker.
    if remote_manifest != local_manifest:
        raise ValueError("Published batch manifest mismatch.")

    return local_manifest