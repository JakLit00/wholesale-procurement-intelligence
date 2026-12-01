import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from wholesale_procurement.extraction.archive import collect_snapshots
from wholesale_procurement.extraction.http_capture import capture_http_market
from wholesale_procurement.extraction.targpiast_capture import capture_targpiast
from wholesale_procurement.quality.reporting import build_quality_report
from wholesale_procurement.standardization.reference_data import ReferenceData
from wholesale_procurement.storage.batches import BatchPublication, publish_batch
from wholesale_procurement.storage.layout import PROCESSED_DIRECTORY
from wholesale_procurement.storage.observations import (
    ObservationDatasets,
    prepare_observation_datasets,
)
from wholesale_procurement.versioning.pipeline import (
    VersioningResult,
    build_versioned_batch,
)

logger = logging.getLogger(__name__)

RAW_DIRECTORY = Path("data/raw")

HTTP_MARKET_CODES = ("zjazdowa", "wgro", "elizowka")


@dataclass(frozen=True)
class ProcessingResult:
    prepared: ObservationDatasets
    publication: BatchPublication


def capture_recent_targpiast(
    lookback_days: int,
    raw_directory: Path = RAW_DIRECTORY,
    *,
    as_of_date: date | None = None,
) -> int:
    if lookback_days < 0:
        raise ValueError("Lookback days cannot be negative.")

    if as_of_date is None:
        as_of_date = datetime.now(
            ZoneInfo("Europe/Warsaw")
        ).date()

    start_date = as_of_date - timedelta(days=lookback_days)

    # Revisit recent publications to detect late corrections.
    return capture_targpiast(
        start_date=start_date,
        end_date=as_of_date,
        output_directory=raw_directory / "targpiast",
        headless=True,
        refresh=True,
    )


def extract_current_data(
    lookback_days: int,
    raw_directory: Path = RAW_DIRECTORY,
) -> None:
    if lookback_days < 0:
        raise ValueError("Lookback days cannot be negative.")

    for market_code in HTTP_MARKET_CODES:
        logger.info("Starting extraction: %s", market_code)

        capture_http_market(
            market_code=market_code,
            raw_directory=raw_directory,
        )

    logger.info("Starting extraction: targpiast")

    capture_recent_targpiast(
        lookback_days=lookback_days,
        raw_directory=raw_directory,
    )


def read_versioned_archive(
    raw_directory: Path = RAW_DIRECTORY,
) -> VersioningResult:
    records, inventory = collect_snapshots(
        raw_directory=raw_directory,
    )

    return build_versioned_batch(
        records,
        inventory,
    )


def process_versioned_archive(
    versioned: VersioningResult,
    reference: ReferenceData,
    output_directory: Path = PROCESSED_DIRECTORY,
) -> ProcessingResult:
    logger.info("Standardizing and validating source observations.")

    prepared = prepare_observation_datasets(
        versioned,
        reference,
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

    logger.info("Publishing Parquet batch.")

    publication = publish_batch(
        datasets=datasets,
        report=report,
        output_directory=output_directory,
    )

    return ProcessingResult(
        prepared=prepared,
        publication=publication,
    )