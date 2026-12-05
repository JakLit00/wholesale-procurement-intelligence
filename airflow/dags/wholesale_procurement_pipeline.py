import logging
from contextlib import chdir
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TypedDict
from zoneinfo import ZoneInfo

import pendulum
from airflow.exceptions import AirflowSkipException
from airflow.sdk import Param, dag, get_current_context, task

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path("/opt/airflow/project")

MARKETS = (
    "zjazdowa",
    "wgro",
    "elizowka",
    "targpiast",
)


class RunConfig(TypedDict):
    offline: bool
    lookback_days: int
    as_of_date: str


@dag(
    dag_id="wholesale_procurement_pipeline",
    description="Extract, validate, load and transform wholesale market price data.",
    start_date=pendulum.datetime(2026, 12, 1, tz="Europe/Warsaw"),
    schedule="0 18 * * 1-5",
    catchup=False,
    max_active_runs=1,
    max_active_tasks=4,
    params={
        "offline": Param(
            False,
            type="boolean",
            description="Process existing snapshots without network extraction.",
        ),
        "lookback_days": Param(
            7,
            type="integer",
            minimum=0,
            maximum=30,
            description="Number of previous days to refresh for Targpiast.",
        ),
    },
    tags=["procurement", "wholesale", "data-pipeline"],
)
def wholesale_procurement_pipeline():

    @task(
        multiple_outputs=False,
        retries=0,
        execution_timeout=timedelta(minutes=1),
    )
    def initialize_run() -> RunConfig:
        context = get_current_context()
        params = context["params"]

        now = datetime.now(ZoneInfo("Europe/Warsaw"))

        if context["dag_run"].run_type == "scheduled":
            scheduled_at = context["logical_date"].astimezone(
                ZoneInfo("Europe/Warsaw")
            )

            # Ignore stale scheduled runs after an instance restart.
            if scheduled_at.date() != now.date() or now.weekday() >= 5:
                raise AirflowSkipException(
                    "Scheduled run is outdated or outside weekdays."
                )

        for market_code in MARKETS:
            directory = PROJECT_ROOT / "data" / "raw" / market_code

            if not directory.is_dir():
                raise FileNotFoundError(
                    f"Missing raw directory: {directory}"
                )

            if not any(directory.glob("*.html")):
                raise ValueError(
                    f"No existing snapshots for {market_code}."
                )

        config: RunConfig = {
            "offline": params["offline"],
            "lookback_days": params["lookback_days"],
            "as_of_date": now.date().isoformat(),
        }

        logger.info("Run configuration: %s", config)

        return config

    @task(
        multiple_outputs=False,
        retries=2,
        retry_delay=timedelta(seconds=30),
        execution_timeout=timedelta(minutes=2),
    )
    def extract_http(
        market_code: str,
        config: RunConfig,
    ) -> dict[str, str | int]:
        from wholesale_procurement.extraction.http_capture import (
            capture_http_market,
        )

        if config["offline"]:
            logger.info("Offline mode: %s extraction omitted.", market_code)

            return {
                "market_code": market_code,
                "status": "offline",
                "snapshots": 0,
            }

        with chdir(PROJECT_ROOT):
            path, records = capture_http_market(market_code)

        return {
            "market_code": market_code,
            "status": "completed",
            "snapshots": 1,
            "records": len(records),
            "snapshot": path.as_posix(),
        }

    @task(
        multiple_outputs=False,
        retries=2,
        retry_delay=timedelta(minutes=1),
        execution_timeout=timedelta(minutes=10),
    )
    def extract_targpiast(
        config: RunConfig,
    ) -> dict[str, str | int]:
        from wholesale_procurement.execution import (
            capture_recent_targpiast,
        )

        if config["offline"]:
            logger.info("Offline mode: Targpiast extraction omitted.")

            return {
                "market_code": "targpiast",
                "status": "offline",
                "snapshots": 0,
            }

        with chdir(PROJECT_ROOT):
            downloaded_count = capture_recent_targpiast(
                lookback_days=config["lookback_days"],
                as_of_date=date.fromisoformat(config["as_of_date"]),
            )

        return {
            "market_code": "targpiast",
            "status": "completed",
            "snapshots": downloaded_count,
        }

    @task(
        multiple_outputs=False,
        retries=0,
        execution_timeout=timedelta(minutes=5),
    )
    def process_and_publish(
        extractions: list[dict[str, str | int]],
    ) -> dict[str, str | int | bool]:
        from wholesale_procurement.execution import (
            process_versioned_archive,
            read_versioned_archive,
        )
        from wholesale_procurement.standardization.reference_data import (
            load_reference_data,
        )

        logger.info("Extraction results: %s", extractions)

        # Keep snapshot paths relative and consistent across execution environments.
        with chdir(PROJECT_ROOT):
            versioned = read_versioned_archive()

            result = process_versioned_archive(
                versioned=versioned,
                reference=load_reference_data(),
            )

        prepared = result.prepared
        publication = result.publication

        return {
            "extraction_events": len(versioned.extraction_events),
            "publication_versions": len(versioned.publication_versions),
            "metadata_revisions": len(versioned.metadata_revisions),
            "source_observations": len(versioned.observations),
            "accepted_observations": len(prepared.observations),
            "quarantined_observations": len(prepared.quarantine),
            "excluded_records": len(
                prepared.quality_result.excluded_records
            ),
            "batch_id": publication.batch_id,
            "batch_created": publication.created,
            "output_directory": publication.directory.as_posix(),
        }


    @task(
        multiple_outputs=False,
        retries=2,
        retry_delay=timedelta(minutes=1),
        execution_timeout=timedelta(minutes=15),
    )
    def publish_to_s3(
        summary: dict[str, str | int | bool],
    ) -> dict[str, str | int | bool]:
        from wholesale_procurement.execution import (
            publish_archive_to_s3,
        )

        batch_id = summary["batch_id"]

        if not isinstance(batch_id, str):
            raise ValueError("Invalid batch ID in processing summary.")

        # Keep cloud publication independent from local processing
        # so failed uploads can be retried without rebuilding the batch.
        with chdir(PROJECT_ROOT):
            publication = publish_archive_to_s3(
                batch_id=batch_id,
            )

        return {
            **summary,
            **publication,
        }

    @task(
        multiple_outputs=False,
        retries=2,
        retry_delay=timedelta(minutes=1),
        execution_timeout=timedelta(minutes=15),
    )
    def load_to_snowflake(
        summary: dict[str, str | int | bool],
    ) -> dict[str, str | int | bool]:
        from wholesale_procurement.execution import (
            load_batch_to_snowflake,
        )

        batch_id = summary["batch_id"]

        if not isinstance(batch_id, str):
            raise ValueError("Invalid batch ID in publication summary.")

        with chdir(PROJECT_ROOT):
            loading = load_batch_to_snowflake(
                batch_id=batch_id,
            )

        return {
            **summary,
            **loading,
        }

    @task(
        multiple_outputs=False,
        retries=1,
        retry_delay=timedelta(minutes=1),
        execution_timeout=timedelta(minutes=16),
    )
    def transform_with_dbt(
        summary: dict[str, str | int | bool],
    ) -> dict[str, str | int | bool]:
        from wholesale_procurement.execution import (
            transform_snowflake_data,
        )

        transformation = transform_snowflake_data(
            project_directory=PROJECT_ROOT / "dbt",
        )

        return {
            **summary,
            **transformation,
        }

    @task(
        retries=0,
        execution_timeout=timedelta(minutes=1),
    )
    def summarize_run(
        summary: dict[str, str | int | bool],
    ) -> None:
        logger.info("=== PIPELINE SUMMARY ===")

        for key, value in summary.items():
            label = key.replace("_", " ").capitalize()
            logger.info("%s: %s", label, value)

        logger.info("Pipeline completed successfully.")

    config = initialize_run()

    zjazdowa_result = extract_http.override(
        task_id="extract_zjazdowa"
    )("zjazdowa", config)

    wgro_result = extract_http.override(
        task_id="extract_wgro"
    )("wgro", config)

    elizowka_result = extract_http.override(
        task_id="extract_elizowka"
    )("elizowka", config)

    targpiast_result = extract_targpiast(config)

    summary = process_and_publish(
        [
            zjazdowa_result,
            wgro_result,
            elizowka_result,
            targpiast_result,
        ]
    )

    publication_summary = publish_to_s3(summary)

    loading_summary = load_to_snowflake(publication_summary)

    transformation_summary = transform_with_dbt(loading_summary)

    summarize_run(transformation_summary)


wholesale_procurement_pipeline()