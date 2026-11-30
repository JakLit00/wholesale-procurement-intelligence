import pyarrow as pa

QUANTITY_TYPE = pa.decimal128(18, 6)
QUOTED_PRICE_TYPE = pa.decimal128(18, 6)

# Preserve the precision produced by Decimal-based unit conversion.
STANDARD_PRICE_TYPE = pa.decimal128(38, 28)

PUBLICATION_DATE_TYPE = pa.date32()
PUBLICATION_TIME_TYPE = pa.time64("us")
EXTRACTION_TIMESTAMP_TYPE = pa.timestamp("us", tz="UTC")


EXTRACTION_EVENT_SCHEMA = pa.schema(
    [
        pa.field("market_code", pa.string(), nullable=False),
        pa.field("publication_id", pa.string(), nullable=False),
        pa.field("publication_date", PUBLICATION_DATE_TYPE, nullable=False),
        pa.field("publication_time", PUBLICATION_TIME_TYPE),
        pa.field("source_url", pa.string(), nullable=False),
        pa.field("extracted_at", EXTRACTION_TIMESTAMP_TYPE, nullable=False),
        pa.field("content_hash", pa.string(), nullable=False),
        pa.field("source_snapshot", pa.string(), nullable=False),
        pa.field("record_count", pa.int64(), nullable=False),
        pa.field("extraction_event_id", pa.string(), nullable=False),
        pa.field("publication_version_id", pa.string(), nullable=False),
        pa.field("metadata_revision_id", pa.string(), nullable=False),
    ]
)


PUBLICATION_VERSION_SCHEMA = pa.schema(
    [
        pa.field("publication_version_id", pa.string(), nullable=False),
        pa.field("market_code", pa.string(), nullable=False),
        pa.field("publication_id", pa.string(), nullable=False),
        pa.field("content_hash", pa.string(), nullable=False),
    ]
)


METADATA_REVISION_SCHEMA = pa.schema(
    [
        pa.field("metadata_revision_id", pa.string(), nullable=False),
        pa.field("market_code", pa.string(), nullable=False),
        pa.field("publication_id", pa.string(), nullable=False),
        pa.field("publication_date", PUBLICATION_DATE_TYPE, nullable=False),
        pa.field("publication_time", PUBLICATION_TIME_TYPE),
        pa.field("source_url", pa.string(), nullable=False),
    ]
)


OBSERVATION_SCHEMA = pa.schema(
    [
        # Source metadata and original values.
        pa.field("market_code", pa.string(), nullable=False),
        pa.field("source_url", pa.string(), nullable=False),
        pa.field("publication_id", pa.string(), nullable=False),
        pa.field("publication_date", PUBLICATION_DATE_TYPE, nullable=False),
        pa.field("publication_time", PUBLICATION_TIME_TYPE),
        pa.field("extracted_at", EXTRACTION_TIMESTAMP_TYPE, nullable=False),
        pa.field("content_hash", pa.string(), nullable=False),
        pa.field("category_raw", pa.string()),
        pa.field("product_name_raw", pa.string(), nullable=False),
        pa.field("origin_raw", pa.string()),
        pa.field("packaging_raw", pa.string()),
        pa.field("price_range_raw", pa.string()),
        pa.field("min_price_raw", pa.string()),
        pa.field("max_price_raw", pa.string()),
        pa.field("source_snapshot", pa.string(), nullable=False),

        # Canonical product mapping.
        pa.field("canonical_product_code", pa.string()),
        pa.field("mapping_status", pa.string(), nullable=False),
        pa.field("mapping_confidence", pa.string(), nullable=False),
        pa.field("requires_manual_review", pa.bool_(), nullable=False),
        pa.field("mapping_source", pa.string(), nullable=False),
        pa.field("canonical_product_name_pl", pa.string()),
        pa.field("canonical_product_name_en", pa.string()),
        pa.field("product_category", pa.string()),
        pa.field("product_family", pa.string()),
        pa.field("product_variety", pa.string()),

        # Normalized source prices.
        pa.field("quoted_price_min_pln", QUOTED_PRICE_TYPE),
        pa.field("quoted_price_max_pln", QUOTED_PRICE_TYPE),
        pa.field("quoted_price_midpoint_pln", QUOTED_PRICE_TYPE),
        pa.field("price_kind", pa.string()),
        pa.field("price_status", pa.string(), nullable=False),
        pa.field("price_issue", pa.string()),

        # Unit normalization and converted prices.
        pa.field("standard_unit", pa.string()),
        pa.field("quantity_in_standard_unit", QUANTITY_TYPE),
        pa.field("price_basis_quantity", QUANTITY_TYPE),
        pa.field("price_basis", pa.string()),
        pa.field("unit_mapping_status", pa.string(), nullable=False),
        pa.field("unit_mapping_reason", pa.string()),
        pa.field("standard_price_min_pln", STANDARD_PRICE_TYPE),
        pa.field("standard_price_max_pln", STANDARD_PRICE_TYPE),
        pa.field("standard_price_midpoint_pln", STANDARD_PRICE_TYPE),
        pa.field("conversion_status", pa.string(), nullable=False),

        # Product origin.
        pa.field("origin_status", pa.string()),
        pa.field("country_code", pa.string()),
        pa.field("origin_mapping_source", pa.string(), nullable=False),

        # Deterministic identities and extraction lineage.
        pa.field("publication_version_id", pa.string(), nullable=False),
        pa.field("raw_row_hash", pa.string(), nullable=False),
        pa.field("occurrence_ordinal", pa.int64(), nullable=False),
        pa.field("observation_id", pa.string(), nullable=False),
        pa.field("extraction_event_id", pa.string(), nullable=False),
    ]
)


# Quarantined records retain the same structure as accepted observations.
QUARANTINE_SCHEMA = OBSERVATION_SCHEMA


DATASET_SCHEMAS = {
    "extraction_events": EXTRACTION_EVENT_SCHEMA,
    "publication_versions": PUBLICATION_VERSION_SCHEMA,
    "metadata_revisions": METADATA_REVISION_SCHEMA,
    "observations": OBSERVATION_SCHEMA,
    "quarantine": QUARANTINE_SCHEMA,
}