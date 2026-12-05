SELECT
    batch_id,
    market_code,
    publication_id,
    publication_version_id,
    metadata_revision_id,
    extraction_event_id,
    publication_date,
    publication_time,
    extracted_at,
    source_url,
    content_hash
FROM {{ ref('stg_extraction_events') }}
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY market_code, publication_id
    ORDER BY extracted_at DESC, extraction_event_id DESC
) = 1