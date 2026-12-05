import logging
from contextlib import closing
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
from wholesale_procurement.storage.s3 import create_s3_client
from wholesale_procurement.storage.s3_config import load_s3_settings
from wholesale_procurement.storage.s3_publication import (
    publish_processed_batch,
    publish_raw_archive,
)
from wholesale_procurement.versioning.pipeline import (
    VersioningResult,
    build_versioned_batch,
)
from wholesale_procurement.warehouse.config import load_snowflake_settings
from wholesale_procurement.warehouse.connection import create_snowflake_connection
from wholesale_procurement.warehouse.dbt_config import load_dbt_settings
from wholesale_procurement.warehouse.dbt_runner import run_dbt_build
from wholesale_procurement.warehouse.loader import load_batch
from wholesale_procurement.warehouse.manifest import load_published_manifest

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

def publish_archive_to_s3(
    batch_id: str,
    raw_directory: Path = RAW_DIRECTORY,
    output_directory: Path = PROCESSED_DIRECTORY,
) -> dict[str, int | bool]:
    """Publish the raw archive and the current processed batch to S3."""
    settings = load_s3_settings()

    # Local execution and CI must not require AWS credentials.
    if not settings.enabled:
        logger.info("S3 publication is disabled.")

        return {
            "s3_enabled": False,
            "s3_raw_uploaded": 0,
            "s3_raw_skipped": 0,
            "s3_processed_uploaded": 0,
            "s3_processed_skipped": 0,
        }

    with closing(create_s3_client(settings.region)) as client:
        # Preserve source snapshots before publishing derived datasets.
        raw_result = publish_raw_archive(
            client=client,
            bucket=settings.bucket,
            raw_directory=raw_directory,
        )

        processed_result = publish_processed_batch(
            client=client,
            bucket=settings.bucket,
            output_directory=output_directory,
            batch_id=batch_id,
        )

    return {
        "s3_enabled": True,
        "s3_raw_uploaded": raw_result.uploaded,
        "s3_raw_skipped": raw_result.skipped,
        "s3_processed_uploaded": processed_result.uploaded,
        "s3_processed_skipped": processed_result.skipped,
    }

def load_batch_to_snowflake(
    batch_id: str,
    output_directory: Path = PROCESSED_DIRECTORY,
) -> dict[str, bool]:
    """Load a published batch into Snowflake."""
    settings = load_snowflake_settings()

    if not settings.enabled:
        logger.info("Snowflake loading is disabled.")

        return {
            "snowflake_enabled": False,
            "snowflake_batch_loaded": False,
            "snowflake_batch_skipped": False,
        }

    s3_settings = load_s3_settings()

    if not s3_settings.enabled:
        raise ValueError(
            "Snowflake loading requires S3 publication to be enabled."
        )

    with closing(create_s3_client(s3_settings.region)) as client:
        manifest = load_published_manifest(
            client=client,
            bucket=s3_settings.bucket,
            output_directory=output_directory,
            batch_id=batch_id,
        )

    with closing(create_snowflake_connection(settings.account)) as connection:
        loaded = load_batch(
            connection=connection,
            manifest=manifest,
        )

    logger.info(
        "Snowflake loading completed: batch_id=%s, loaded=%s",
        batch_id,
        loaded,
    )

    return {
        "snowflake_enabled": True,
        "snowflake_batch_loaded": loaded,
        "snowflake_batch_skipped": not loaded,
    }

def transform_snowflake_data(
    project_directory: Path,
) -> dict[str, bool]:
    """Build and validate analytical models in Snowflake."""
    settings = load_dbt_settings()

    if not settings.enabled:
        logger.info("dbt transformation is disabled.")

        return {
            "dbt_enabled": False,
            "dbt_build_completed": False,
        }

    snowflake_settings = load_snowflake_settings()

    if not snowflake_settings.enabled:
        raise ValueError(
            "dbt transformation requires Snowflake loading to be enabled."
        )

    run_dbt_build(
        project_directory=project_directory,
        account=snowflake_settings.account,
    )

    logger.info("dbt transformation completed.")

    return {
        "dbt_enabled": True,
        "dbt_build_completed": True,
    }