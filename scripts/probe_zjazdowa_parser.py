from datetime import UTC, datetime, timedelta
from pathlib import Path

from wholesale_procurement.extraction.zjazdowa import (
    build_extracted_dataframe,
    calculate_content_hash,
    parse_product_rows,
)

raw_directory = Path("data/raw/zjazdowa")
latest_file = max(raw_directory.glob("*.html"), default=None)

if latest_file is None:
    raise FileNotFoundError("No Zjazdowa HTML files found.")

html = latest_file.read_bytes()

extracted_at = datetime.strptime(
    latest_file.stem,
    "%Y%m%dT%H%M%S%fZ",
).replace(tzinfo=UTC)

df = build_extracted_dataframe(html, extracted_at)

publication_id = df["publication_id"].iloc[0]
original_hash = df["content_hash"].iloc[0]

print(f"Source file: {latest_file}")
print(f"DataFrame shape: {df.shape}")
print(f"Publication ID: {publication_id}")
print(f"Content hash: {original_hash}")
print(f"Hash length: {len(original_hash)}")

print("\nRecords by category:")
print(df["category_raw"].value_counts())

records = parse_product_rows(html)

repeated_hash = calculate_content_hash(records)
reordered_hash = calculate_content_hash(list(reversed(records)))

modified_records = [record.copy() for record in records]
modified_records[0]["min_price_raw"] = "999,99"

modified_hash = calculate_content_hash(modified_records)

later_df = build_extracted_dataframe(
    html,
    extracted_at + timedelta(hours=1),
)

print("\nContent hash checks:")
print(f"Repeated parsing: {original_hash == repeated_hash}")
print(f"Reversed record order: {original_hash == reordered_hash}")
print(f"Price change detected: {original_hash != modified_hash}")
print(
    f"Extraction time ignored: "
    f"{original_hash == later_df['content_hash'].iloc[0]}"
)