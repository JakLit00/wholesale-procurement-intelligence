import argparse
import logging
import os
from pathlib import Path

from wholesale_procurement.execution import (
    extract_current_data,
    process_versioned_archive,
    read_versioned_archive,
)
from wholesale_procurement.standardization.reference_data import (
    load_reference_data,
)
from wholesale_procurement.versioning.pipeline import VersioningResult

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def print_archive_changes(
    before: VersioningResult,
    after: VersioningResult,
) -> None:
    previous_publications = set(
        before.publication_versions["publication_id"]
    )

    current_publications = set(
        after.publication_versions["publication_id"]
    )

    previous_versions = set(
        before.publication_versions["publication_version_id"]
    )

    new_versions = after.publication_versions.loc[
        ~after.publication_versions[
            "publication_version_id"
        ].isin(previous_versions)
    ]

    corrected_versions = new_versions.loc[
        new_versions["publication_id"].isin(
            previous_publications
        )
    ]

    new_observations = after.observations.loc[
        ~after.observations["observation_id"].isin(
            before.observations["observation_id"]
        )
    ]

    new_events = after.extraction_events.loc[
        ~after.extraction_events["extraction_event_id"].isin(
            before.extraction_events["extraction_event_id"]
        )
    ]

    new_revisions = after.metadata_revisions.loc[
        ~after.metadata_revisions["metadata_revision_id"].isin(
            before.metadata_revisions["metadata_revision_id"]
        )
    ]

    print("\n=== ARCHIVE CHANGES ===")

    print("New extraction events:", len(new_events))

    print(
        "New publications:",
        len(current_publications - previous_publications),
    )

    print("New content versions:", len(new_versions))
    print("New versions of existing publications:", len(corrected_versions))
    print("New metadata revisions:", len(new_revisions))
    print("New source observations:", len(new_observations))

    if not new_observations.empty:
        print("\nNew observations by market:")
        print(new_observations.groupby("market_code").size())


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the local wholesale procurement pipeline."
    )

    parser.add_argument(
        "--offline",
        action="store_true",
        help="Process existing snapshots without network requests.",
    )

    parser.add_argument(
        "--lookback-days",
        type=int,
        default=7,
        help="Number of previous days to refresh for Targpiast.",
    )

    args = parser.parse_args()

    if args.lookback_days < 0:
        parser.error("Lookback days cannot be negative.")

    if Path.cwd().resolve() != PROJECT_ROOT:
        parser.error("Run the pipeline from the project root.")

    os.environ.setdefault("GX_ANALYTICS_ENABLED", "False")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    print("\n=== WHOLESALE PROCUREMENT PIPELINE ===")
    print("Offline mode:", args.offline)

    print("\n=== EXISTING ARCHIVE ===")

    before = read_versioned_archive()

    if args.offline:
        versioned = before
    else:
        print("\n=== DATA EXTRACTION ===", flush=True)

        extract_current_data(
            lookback_days=args.lookback_days,
        )

        print("\n=== UPDATED ARCHIVE ===")

        versioned = read_versioned_archive()

    print_archive_changes(
        before,
        versioned,
    )

    print("\n=== DATA PROCESSING ===", flush=True)

    result = process_versioned_archive(
        versioned=versioned,
        reference=load_reference_data(),
    )

    prepared = result.prepared
    publication = result.publication

    print("\n=== PIPELINE SUMMARY ===")

    print("Extraction events:", len(versioned.extraction_events))
    print("Publication versions:", len(versioned.publication_versions))
    print("Metadata revisions:", len(versioned.metadata_revisions))
    print("Source observations:", len(versioned.observations))
    print("Accepted observations:", len(prepared.observations))
    print("Quarantined observations:", len(prepared.quarantine))
    print("Excluded records:", len(prepared.quality_result.excluded_records))

    print("Batch ID:", publication.batch_id)
    print("Batch created:", publication.created)
    print("Output directory:", publication.directory)

    print("\nPipeline completed successfully.")


if __name__ == "__main__":
    main()