SELECT
    e.batch_id,
    e.extraction_event_id,
    e.market_code,
    e.publication_id,
    e.publication_version_id,
    e.metadata_revision_id,
    e.publication_date,
    e.publication_time,
    e.extracted_at,
    e.source_url,
    e.source_snapshot,
    e.content_hash,
    e.record_count
FROM {{ source('landing', 'extraction_events') }} AS e
INNER JOIN {{ ref('stg_active_batch') }} AS b
    ON e.batch_id = b.batch_id