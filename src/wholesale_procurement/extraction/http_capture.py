import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from wholesale_procurement.extraction import elizowka, wgro, zjazdowa

logger = logging.getLogger(__name__)

RAW_DIRECTORY = Path("data/raw")

HTTP_MARKETS = {
    "zjazdowa": zjazdowa,
    "wgro": wgro,
    "elizowka": elizowka,
}


def capture_http_market(
    market_code: str,
    raw_directory: Path = RAW_DIRECTORY,
) -> tuple[Path, pd.DataFrame]:
    if market_code not in HTTP_MARKETS:
        raise ValueError(f"Unsupported HTTP market: {market_code}")

    market = HTTP_MARKETS[market_code]

    html, extracted_at = market.fetch_html()

    # Validate the source response before publishing it to the archive.
    records = market.build_extracted_dataframe(html, extracted_at)

    if records.empty:
        raise ValueError(f"No records extracted for {market_code}.")

    timestamp = extracted_at.strftime("%Y%m%dT%H%M%S%fZ")

    output_directory = raw_directory / market_code
    output_directory.mkdir(parents=True, exist_ok=True)

    output_path = output_directory / f"{timestamp}.html"

    # Publish a complete snapshot without replacing existing files.
    with TemporaryDirectory(
        prefix=".snapshot-",
        dir=output_directory,
    ) as temporary_directory:
        staged_path = Path(temporary_directory) / output_path.name

        with staged_path.open("xb") as file:
            file.write(html)
            file.flush()
            os.fsync(file.fileno())

        os.link(staged_path, output_path)

    logger.info("Market: %s", market_code)
    logger.info("Extracted at: %s", extracted_at)
    logger.info("Response size: %s bytes", len(html))
    logger.info("Saved HTML: %s", output_path)
    logger.info("Extracted records: %s", len(records))
    logger.info("Publication ID: %s", records["publication_id"].iloc[0])
    logger.info("Content hash: %s", records["content_hash"].iloc[0])

    return output_path, records