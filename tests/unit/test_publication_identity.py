import re

import pandas as pd
import pytest

from wholesale_procurement.versioning.identity import (
    build_publication_version_id,
    build_publication_versions,
)

HASH_A = "a" * 64
HASH_B = "b" * 64


def test_publication_version_id_is_deterministic() -> None:
    first = build_publication_version_id(
        "targpiast",
        "targpiast:1411",
        HASH_A,
    )

    second = build_publication_version_id(
        "targpiast",
        "targpiast:1411",
        HASH_A,
    )

    assert first == second
    assert re.fullmatch(r"[a-f0-9]{64}", first)


def test_different_publications_and_contents_have_distinct_ids() -> None:
    identities = {
        build_publication_version_id(
            "targpiast",
            "targpiast:1411",
            HASH_A,
        ),
        build_publication_version_id(
            "targpiast",
            "targpiast:1411",
            HASH_B,
        ),
        build_publication_version_id(
            "targpiast",
            "targpiast:1410",
            HASH_A,
        ),
        build_publication_version_id(
            "wgro",
            "wgro:2026-11-30",
            HASH_A,
        ),
    }

    assert len(identities) == 4


@pytest.mark.parametrize(
    ("market_code", "publication_id", "content_hash"),
    [
        ("", "targpiast:1411", HASH_A),
        ("wgro", "targpiast:1411", HASH_A),
        ("targpiast", "targpiast:", HASH_A),
        ("targpiast", "targpiast:1411", "abc"),
        ("targpiast", "targpiast:1411", "A" * 64),
        ("targpiast", "targpiast:1411", "g" * 64),
    ],
)
def test_reject_invalid_version_identity(
    market_code: str,
    publication_id: str,
    content_hash: str,
) -> None:
    with pytest.raises(ValueError):
        build_publication_version_id(
            market_code,
            publication_id,
            content_hash,
        )


def test_build_publication_versions() -> None:
    records = pd.DataFrame(
        {
            "market_code": [
                "targpiast",
                "targpiast",
                "targpiast",
                "targpiast",
            ],
            "publication_id": [
                "targpiast:1411",
                "targpiast:1411",
                "targpiast:1411",
                "targpiast:1410",
            ],
            "content_hash": [
                HASH_A,
                HASH_A,
                HASH_B,
                HASH_A,
            ],
            "product_name_raw": [
                "Potatoes",
                "Carrots",
                "Potatoes",
                "Potatoes",
            ],
        }
    )

    original = records.copy(deep=True)

    versions = build_publication_versions(records)

    assert versions.shape == (3, 4)
    assert versions["publication_version_id"].is_unique

    # A corrected publication must retain both content versions.
    corrected = versions.loc[
        versions["publication_id"].eq("targpiast:1411")
    ]

    assert len(corrected) == 2

    assert set(corrected["content_hash"]) == {
        HASH_A,
        HASH_B,
    }

    reordered = build_publication_versions(
        records.iloc[::-1]
    )

    pd.testing.assert_frame_equal(
        versions,
        reordered,
    )

    pd.testing.assert_frame_equal(
        records,
        original,
    )


def test_reject_missing_version_columns() -> None:
    records = pd.DataFrame(
        {"market_code": ["targpiast"]}
    )

    with pytest.raises(
        ValueError,
        match="Missing publication version columns",
    ):
        build_publication_versions(records)


def test_empty_records_return_empty_versions() -> None:
    records = pd.DataFrame(
        columns=[
            "market_code",
            "publication_id",
            "content_hash",
        ]
    )

    versions = build_publication_versions(records)

    assert versions.empty

    assert versions.columns.tolist() == [
        "publication_version_id",
        "market_code",
        "publication_id",
        "content_hash",
    ]