import hashlib
import json
from datetime import UTC, datetime

import requests

USER_AGENT = "WholesaleProcurementPortfolio/0.1"
REQUEST_TIMEOUT = (5, 30)
MAX_HTML_BYTES = 2 * 1024 * 1024


def fetch_source_html(
    source_url: str,
    source_name: str,
    user_agent: str = USER_AGENT,
    timeout: tuple[int, int] = REQUEST_TIMEOUT,
    max_html_bytes: int = MAX_HTML_BYTES,
) -> tuple[bytes, datetime]:
    with requests.get(
        source_url,
        headers={"User-Agent": user_agent},
        timeout=timeout,
        stream=True,
        allow_redirects=False,
    ) as response:
        response.raise_for_status()

        if response.status_code != 200:
            raise ValueError(
                f"Unexpected {source_name} HTTP status: {response.status_code}"
            )

        content_type = response.headers.get("Content-Type", "")
        media_type = content_type.split(";", 1)[0].strip().lower()

        if media_type != "text/html":
            raise ValueError(
                f"Unexpected {source_name} content type: {content_type}"
            )

        content = bytearray()

        for chunk in response.iter_content(chunk_size=8192):
            content.extend(chunk)

            if len(content) > max_html_bytes:
                raise ValueError(
                    f"{source_name} response exceeds the size limit."
                )

        if not content:
            raise ValueError(f"Empty {source_name} response.")

        return bytes(content), datetime.now(UTC)


def calculate_records_hash(
    records: list[dict[str, str]],
    columns: tuple[str, ...],
) -> str:
    # Ignore row order, but retain duplicate rows so multiplicity affects the hash.
    sorted_records = sorted(
        tuple(record[column] for column in columns)
        for record in records
    )

    serialized_records = json.dumps(
        sorted_records,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    return hashlib.sha256(
        serialized_records.encode("utf-8")
    ).hexdigest()