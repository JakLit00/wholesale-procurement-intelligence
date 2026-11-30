from pathlib import Path

from wholesale_procurement.extraction.elizowka import (
    build_extracted_dataframe,
    fetch_html,
)


def main() -> None:
    html, extracted_at = fetch_html()

    timestamp = extracted_at.strftime("%Y%m%dT%H%M%S%fZ")

    output_path = Path("data/raw/elizowka") / f"{timestamp}.html"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("xb") as file:
        file.write(html)

    print(f"Extracted at: {extracted_at}")
    print(f"Response size: {len(html)} bytes")
    print(f"Saved HTML: {output_path}")

    df = build_extracted_dataframe(html, extracted_at)

    print(f"DataFrame shape: {df.shape}")
    print(f"Publication ID: {df['publication_id'].iloc[0]}")
    print(f"Content hash: {df['content_hash'].iloc[0]}")

    print("\nRecords by category:")
    print(df["category_raw"].value_counts())


if __name__ == "__main__":
    main()