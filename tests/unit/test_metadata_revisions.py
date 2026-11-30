import re
from datetime import UTC, date, datetime, time

import pandas as pd
import pytest

from wholesale_procurement.versioning.identity import (
    build_metadata_revision_id,
    build_metadata_revisions,
)

MARKET_CODE = "targpiast"
PUBLICATION_ID = "targpiast:1411"
PUBLICATION_DATE = date(2026, 11, 27)
PUBLICATION_TIME = time(8, 32, 36)
SOURCE_URL = "https://example.invalid/prices"


def test_metadata_revision_id_is_deterministic() -> None:
    first = build_metadata_revision_id(
        MARKET_CODE,
        PUBLICATION_ID,
        PUBLICATION_DATE,
        PUBLICATION_TIME,
        SOURCE_URL,
    )

    second = build_metadata_revision_id(
        MARKET_CODE,
        PUBLICATION_ID,
        PUBLICATION_DATE,
        PUBLICATION_TIME,
        SOURCE_URL,
    )

    assert first == second
    assert re.fullmatch(r"[a-f0-9]{64}", first)


@pytest.mark.parametrize(
    ("publication_date", "publication_time", "source_url"),
    [
        (
            date(2026, 11, 28),
            PUBLICATION_TIME,
            SOURCE_URL,
        ),
        (
            PUBLICATION_DATE,
            time(10, 30, 14),
            SOURCE_URL,
        ),
        (
            PUBLICATION_DATE,
            PUBLICATION_TIME,
            "https://example.invalid/archive",
        ),
    ],
)
def test_metadata_changes_create_new_revision(
    publication_date: date,
    publication_time: time,
    source_url: str,
) -> None:
    original = build_metadata_revision_id(
        MARKET_CODE,
        PUBLICATION_ID,
        PUBLICATION_DATE,
        PUBLICATION_TIME,
        SOURCE_URL,
    )

    changed = build_metadata_revision_id(
        MARKET_CODE,
        PUBLICATION_ID,
        publication_date,
        publication_time,
        source_url,
    )

    assert original != changed


@pytest.mark.parametrize(
    (
        "market_code",
        "publication_id",
        "publication_date",
        "publication_time",
        "source_url",
    ),
    [
        (
            "",
            PUBLICATION_ID,
            PUBLICATION_DATE,
            PUBLICATION_TIME,
            SOURCE_URL,
        ),
        (
            "wgro",
            PUBLICATION_ID,
            PUBLICATION_DATE,
            PUBLICATION_TIME,
            SOURCE_URL,
        ),
        (
            MARKET_CODE,
            "targpiast:",
            PUBLICATION_DATE,
            PUBLICATION_TIME,
            SOURCE_URL,
        ),
        (
            MARKET_CODE,
            PUBLICATION_ID,
            datetime(2026, 11, 27),
            PUBLICATION_TIME,
            SOURCE_URL,
        ),
        (
            MARKET_CODE,
            PUBLICATION_ID,
            PUBLICATION_DATE,
            time(8, 32, 36, tzinfo=UTC),
            SOURCE_URL,
        ),
        (
            MARKET_CODE,
            PUBLICATION_ID,
            PUBLICATION_DATE,
            PUBLICATION_TIME,
            "",
        ),
    ],
)
def test_reject_invalid_metadata(
    market_code: str,
    publication_id: str,
    publication_date: date,
    publication_time: time | None,
    source_url: str,
) -> None:
    with pytest.raises(ValueError):
        build_metadata_revision_id(
            market_code,
            publication_id,
            publication_date,
            publication_time,
            source_url,
        )


def test_build_metadata_revisions() -> None:
    base: dict[str, object] = {
        "market_code": MARKET_CODE,
        "publication_id": PUBLICATION_ID,
        "publication_date": PUBLICATION_DATE,
        "publication_time": PUBLICATION_TIME,
        "source_url": SOURCE_URL,
        "content_hash": "a" * 64,
        "extracted_at": datetime(
            2026, 11, 30, 10, tzinfo=UTC
        ),
    }

    records = pd.DataFrame(
        [
            base,
            base | {
                "extracted_at": datetime(
                    2026, 11, 30, 11, tzinfo=UTC
                ),
            },
            base | {
                "content_hash": "b" * 64,
            },
            base | {
                "publication_time": time(12),
            },
            base | {
                "publication_id": "targpiast:1410",
            },
        ]
    )

    original = records.copy(deep=True)

    revisions = build_metadata_revisions(records)

    assert revisions.shape == (3, 6)
    assert revisions["metadata_revision_id"].is_unique

    publication_revisions = revisions.loc[
        revisions["publication_id"].eq(PUBLICATION_ID)
    ]

    # Repeated extractions and price corrections do not create metadata revisions.
    assert len(publication_revisions) == 2

    assert set(publication_revisions["publication_time"]) == {
        PUBLICATION_TIME,
        time(12),
    }

    reordered = build_metadata_revisions(
        records.iloc[::-1]
    )

    pd.testing.assert_frame_equal(
        revisions,
        reordered,
    )

    pd.testing.assert_frame_equal(
        records,
        original,
    )


def test_date_only_publication_is_not_midnight() -> None:
    date_only = build_metadata_revision_id(
        MARKET_CODE,
        PUBLICATION_ID,
        PUBLICATION_DATE,
        None,
        SOURCE_URL,
    )

    midnight = build_metadata_revision_id(
        MARKET_CODE,
        PUBLICATION_ID,
        PUBLICATION_DATE,
        time(0),
        SOURCE_URL,
    )

    assert date_only != midnight


def test_missing_time_representations_share_revision() -> None:
    base: dict[str, object] = {
        "market_code": "wgro",
        "publication_id": "wgro:2026-11-30",
        "publication_date": date(2026, 11, 30),
        "source_url": SOURCE_URL,
    }

    records = pd.DataFrame(
        [
            base | {"publication_time": None},
            base | {"publication_time": pd.NA},
            base | {"publication_time": pd.NaT},
        ]
    )

    revisions = build_metadata_revisions(records)

    assert len(revisions) == 1
    assert revisions["publication_time"].isna().all()


def test_reject_missing_publication_date() -> None:
    records = pd.DataFrame(
        [
            {
                "market_code": MARKET_CODE,
                "publication_id": PUBLICATION_ID,
                "publication_date": pd.NaT,
                "publication_time": PUBLICATION_TIME,
                "source_url": SOURCE_URL,
            }
        ]
    )

    with pytest.raises(
        ValueError,
        match="Invalid publication date",
    ):
        build_metadata_revisions(records)


def test_reject_missing_metadata_columns() -> None:
    records = pd.DataFrame(
        {"market_code": [MARKET_CODE]}
    )

    with pytest.raises(
        ValueError,
        match="Missing metadata revision columns",
    ):
        build_metadata_revisions(records)


def test_empty_records_return_empty_revisions() -> None:
    records = pd.DataFrame(
        columns=[
            "market_code",
            "publication_id",
            "publication_date",
            "publication_time",
            "source_url",
        ]
    )

    revisions = build_metadata_revisions(records)

    assert revisions.empty

    assert revisions.columns.tolist() == [
        "metadata_revision_id",
        "market_code",
        "publication_id",
        "publication_date",
        "publication_time",
        "source_url",
    ]