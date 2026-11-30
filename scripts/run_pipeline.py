import argparse
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from wholesale_procurement.extraction.archive import collect_snapshots
from wholesale_procurement.quality.reporting import build_quality_report
from wholesale_procurement.standardization.reference_data import (
    load_reference_data,
)
from wholesale_procurement.storage.batches import publish_batch
from wholesale_procurement.storage.layout import PROCESSED_DIRECTORY
from wholesale_procurement.storage.observations import (
    prepare_observation_datasets,
)
from wholesale_procurement.versioning.pipeline import (
    VersioningResult,
    build_versioned_batch,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]

HTTP_SCRIPTS = {
    "zjazdowa": "scripts/probe_zjazdowa.py",
    "wgro": "scripts/probe_wgro.py",
    "elizowka": "scripts/probe_elizowka.py",
}

TARGPIAST_SCRIPT = "scripts/backfill_targpiast.py"


def run_extraction_script(
    script: str,
    *arguments: str,
) -> None:
    print(f"\nRunning extraction: {script}", flush=True)

    subprocess.run(
        [
            sys.executable,
            script,
            *arguments,
        ],
        cwd=PROJECT_ROOT,
        check=True,
    )


def extract_current_data(
    lookback_days: int,
) -> None:
    required_scripts = [
        *HTTP_SCRIPTS.values(),
        TARGPIAST_SCRIPT,
    ]

    for script in required_scripts:
        if not (PROJECT_ROOT / script).is_file():
            raise FileNotFoundError(
                f"Extraction script not found: {script}"
            )

    for market_code, script in HTTP_SCRIPTS.items():
        directory = PROJECT_ROOT / "data" / "raw" / market_code

        existing_files = set(directory.glob("*.html"))

        run_extraction_script(script)

        current_files = set(directory.glob("*.html"))

        if not current_files.difference(existing_files):
            raise RuntimeError(
                f"No new snapshot saved for {market_code}."
            )

    today = datetime.now(
        ZoneInfo("Europe/Warsaw")
    ).date()

    start_date = today - timedelta(days=lookback_days)

    # Revisit recent publications to detect late corrections.
    run_extraction_script(
        TARGPIAST_SCRIPT,
        "--start-date",
        start_date.isoformat(),
        "--end-date",
        today.isoformat(),
        "--headless",
        "--refresh",
    )


def read_versioned_archive() -> VersioningResult:
    records, inventory = collect_snapshots()

    return build_versioned_batch(
        records,
        inventory,
    )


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

    print("\n=== WHOLESALE PROCUREMENT PIPELINE ===")
    print("Offline mode:", args.offline)

    print("\n=== EXISTING ARCHIVE ===")

    before = read_versioned_archive()

    if args.offline:
        versioned = before

    else:
        print("\n=== DATA EXTRACTION ===")

        extract_current_data(
            lookback_days=args.lookback_days,
        )

        print("\n=== UPDATED ARCHIVE ===")

        versioned = read_versioned_archive()

    print_archive_changes(
        before,
        versioned,
    )

    print("\n=== STANDARDIZATION AND DATA QUALITY ===")

    prepared = prepare_observation_datasets(
        versioned,
        load_reference_data(),
    )

    report = build_quality_report(
        prepared.quality_result
    )

    datasets = {
        "extraction_events": versioned.extraction_events,
        "publication_versions": versioned.publication_versions,
        "metadata_revisions": versioned.metadata_revisions,
        "observations": prepared.observations,
        "quarantine": prepared.quarantine,
    }

    print("\n=== PARQUET PUBLICATION ===")

    publication = publish_batch(
        datasets=datasets,
        report=report,
        output_directory=PROCESSED_DIRECTORY,
    )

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