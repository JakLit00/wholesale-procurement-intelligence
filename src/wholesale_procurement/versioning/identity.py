import hashlib
import json
import re
from datetime import date, datetime, time

import pandas as pd

PUBLICATION_VERSION_KEY = [
    "market_code",
    "publication_id",
    "content_hash",
]

METADATA_REVISION_KEY = [
    "market_code",
    "publication_id",
    "publication_date",
    "publication_time",
    "source_url",
]


def validate_publication_identity(
    market_code: str,
    publication_id: str,
) -> None:
    if not isinstance(market_code, str) or not market_code.strip():
        raise ValueError("Invalid market code.")

    prefix = f"{market_code}:"

    if (
        not isinstance(publication_id, str)
        or not publication_id.startswith(prefix)
        or not publication_id[len(prefix):].strip()
    ):
        raise ValueError("Invalid publication ID.")


def hash_identity(values: list[str | None]) -> str:
    # Structured serialization prevents ambiguous concatenation of key values.
    payload = json.dumps(
        values,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    return hashlib.sha256(
        payload.encode("utf-8")
    ).hexdigest()


def build_publication_version_id(
    market_code: str,
    publication_id: str,
    content_hash: str,
) -> str:
    validate_publication_identity(
        market_code,
        publication_id,
    )

    if (
        not isinstance(content_hash, str)
        or re.fullmatch(r"[a-f0-9]{64}", content_hash) is None
    ):
        raise ValueError("Invalid content hash.")

    # Extraction timestamps are excluded so repeated downloads retain the same ID.
    return hash_identity(
        [
            market_code,
            publication_id,
            content_hash,
        ]
    )


def build_publication_versions(
    records: pd.DataFrame,
) -> pd.DataFrame:
    missing_columns = (
        set(PUBLICATION_VERSION_KEY)
        - set(records.columns)
    )

    if missing_columns:
        raise ValueError(
            f"Missing publication version columns: "
            f"{sorted(missing_columns)}"
        )

    # Repeated extractions share a content version, while corrections remain distinct.
    versions = (
        records[PUBLICATION_VERSION_KEY]
        .drop_duplicates()
        .sort_values(PUBLICATION_VERSION_KEY)
        .reset_index(drop=True)
        .copy()
    )

    version_ids = [
        build_publication_version_id(
            market_code=market_code,
            publication_id=publication_id,
            content_hash=content_hash,
        )
        for market_code, publication_id, content_hash
        in versions.itertuples(index=False, name=None)
    ]

    versions.insert(
        0,
        "publication_version_id",
        pd.Series(
            version_ids,
            index=versions.index,
            dtype="string",
        ),
    )

    return versions


def build_metadata_revision_id(
    market_code: str,
    publication_id: str,
    publication_date: date,
    publication_time: time | None,
    source_url: str,
) -> str:
    validate_publication_identity(
        market_code,
        publication_id,
    )

    if (
        not isinstance(publication_date, date)
        or isinstance(publication_date, datetime)
    ):
        raise ValueError("Invalid publication date.")

    if publication_time is not None:
        if (
            not isinstance(publication_time, time)
            or publication_time.tzinfo is not None
        ):
            raise ValueError("Invalid local publication time.")

    if not isinstance(source_url, str) or not source_url.strip():
        raise ValueError("Invalid source URL.")

    # Preserve date-only publications without inventing a midnight timestamp.
    serialized_time = (
        publication_time.isoformat()
        if publication_time is not None
        else None
    )

    # Content changes and extraction events are independent of metadata revisions.
    return hash_identity(
        [
            market_code,
            publication_id,
            publication_date.isoformat(),
            serialized_time,
            source_url,
        ]
    )


def build_metadata_revisions(
    records: pd.DataFrame,
) -> pd.DataFrame:
    missing_columns = (
        set(METADATA_REVISION_KEY)
        - set(records.columns)
    )

    if missing_columns:
        raise ValueError(
            f"Missing metadata revision columns: "
            f"{sorted(missing_columns)}"
        )

    unique_metadata = (
        records[METADATA_REVISION_KEY]
        .drop_duplicates()
    )

    rows: list[dict[str, object]] = []

    for (
        market_code,
        publication_id,
        publication_date,
        publication_time,
        source_url,
    ) in unique_metadata.itertuples(index=False, name=None):

        # Normalize pandas missing values to the same date-only identity.
        if pd.isna(publication_time):
            publication_time = None

        revision_id = build_metadata_revision_id(
            market_code=market_code,
            publication_id=publication_id,
            publication_date=publication_date,
            publication_time=publication_time,
            source_url=source_url,
        )

        rows.append(
            {
                "metadata_revision_id": revision_id,
                "market_code": market_code,
                "publication_id": publication_id,
                "publication_date": publication_date,
                "publication_time": publication_time,
                "source_url": source_url,
            }
        )

    revisions = pd.DataFrame(
        rows,
        columns=[
            "metadata_revision_id",
            *METADATA_REVISION_KEY,
        ],
    )

    revisions["metadata_revision_id"] = (
        revisions["metadata_revision_id"]
        .astype("string")
    )

    return (
        revisions
        .drop_duplicates(subset=["metadata_revision_id"])
        .sort_values("metadata_revision_id")
        .reset_index(drop=True)
    )