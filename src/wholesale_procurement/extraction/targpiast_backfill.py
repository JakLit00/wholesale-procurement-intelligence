import logging
from datetime import date, datetime
from pathlib import Path
from time import sleep

from bs4 import BeautifulSoup
from selenium.webdriver.remote.webdriver import WebDriver

from wholesale_procurement.extraction.common import MAX_HTML_BYTES
from wholesale_procurement.extraction.targpiast import (
    MARKET_CODE,
    PUBLICATION_DATETIME_FORMAT,
    SELECT_ID,
)
from wholesale_procurement.extraction.targpiast_browser import (
    extract_publication,
    load_snapshot,
    open_price_page,
)

logger = logging.getLogger(__name__)

REQUEST_DELAY_SECONDS = 3


def get_archive_publications(
    html: bytes,
    start_date: date,
    end_date: date,
) -> list[tuple[str, str]]:
    if start_date > end_date:
        raise ValueError("Start date cannot be later than end date.")

    soup = BeautifulSoup(html, "html.parser")
    dropdown = soup.select_one(f"#{SELECT_ID}")

    if dropdown is None:
        raise ValueError("Targpiast publication dropdown not found.")

    options = dropdown.select("option")

    if not options:
        raise ValueError("No Targpiast archive publications found.")

    publications = []
    detected_ids = set()

    for option in options:
        publication_id = option.get("value")
        publication_datetime = option.get_text(strip=True)

        if (
            not isinstance(publication_id, str)
            or not publication_id.isdecimal()
        ):
            raise ValueError("Invalid archive publication ID.")

        if publication_id in detected_ids:
            raise ValueError(
                f"Duplicate archive publication ID: {publication_id}"
            )

        detected_ids.add(publication_id)

        published_at = datetime.strptime(
            publication_datetime,
            PUBLICATION_DATETIME_FORMAT,
        )

        if start_date <= published_at.date() <= end_date:
            publications.append(
                (publication_id, publication_datetime)
            )

    return sorted(
        publications,
        key=lambda publication: publication[1],
        reverse=True,
    )


def get_completed_publications(
    output_directory: Path,
) -> set[tuple[str, str]]:
    completed = set()

    for html_path in sorted(output_directory.glob("*.html")):
        try:
            df = load_snapshot(html_path)

        except (ValueError, FileNotFoundError) as error:
            logger.warning(
                "Ignoring invalid snapshot %s: %s",
                html_path.name,
                error,
            )

            continue

        publication_id = str(df["publication_id"].iloc[0])
        publication_date = str(df["publication_date"].iloc[0])
        publication_time = str(df["publication_time"].iloc[0])

        publication_datetime = (
            f"{publication_date} {publication_time}"
        )

        # Include the timestamp so revised publication metadata is fetched again.
        completed.add(
            (publication_id, publication_datetime)
        )

    return completed


def run_backfill(
    driver: WebDriver,
    output_directory: Path,
    start_date: date,
    end_date: date,
    limit: int | None = None,
    *,
    refresh: bool = False,
) -> int:
    if start_date > end_date:
        raise ValueError("Start date cannot be later than end date.")

    if limit is not None and limit <= 0:
        raise ValueError("Backfill limit must be positive.")

    logger.info(
        "Backfill mode: %s",
        "refresh" if refresh else "resume",
    )

    open_price_page(driver)

    html = driver.page_source.encode("utf-8")

    if not html or len(html) > MAX_HTML_BYTES:
        raise ValueError("Invalid Targpiast archive HTML size.")

    publications = get_archive_publications(
        html,
        start_date,
        end_date,
    )

    if not publications:
        logger.warning("No publications found in the requested date range.")
        return 0

    logger.info("Archive publications: %s", len(publications))

    if refresh:
        # Known ID/time pairs may contain revised prices.
        pending = publications

        logger.info(
            "Previously completed publications are eligible for refresh."
        )

    else:
        completed = get_completed_publications(output_directory)

        # Resume avoids downloading previously captured ID/time pairs.
        pending = [
            (publication_id, publication_datetime)
            for publication_id, publication_datetime in publications
            if (
                f"{MARKET_CODE}:{publication_id}",
                publication_datetime,
            ) not in completed
        ]

        logger.info(
            "Already completed: %s",
            len(publications) - len(pending),
        )

    logger.info("Pending publications: %s", len(pending))

    if limit is not None:
        pending = pending[:limit]

    logger.info("Publications planned for this run: %s", len(pending))

    downloaded = 0

    for index, (publication_id, publication_datetime) in enumerate(
        pending,
        start=1,
    ):
        sleep(REQUEST_DELAY_SECONDS)

        logger.info(
            "Extracting publication %s/%s: %s | %s",
            index,
            len(pending),
            publication_id,
            publication_datetime,
        )

        html_path, df = extract_publication(
            driver=driver,
            output_directory=output_directory,
            source_publication_id=publication_id,
            expected_publication_datetime=publication_datetime,
        )

        load_snapshot(html_path)

        downloaded += 1

        logger.info(
            "Saved publication %s: %s records | %s",
            publication_id,
            len(df),
            html_path.name,
        )

    logger.info("Downloaded publications: %s", downloaded)

    return downloaded