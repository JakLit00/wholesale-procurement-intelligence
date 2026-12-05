SELECT
    m.batch_id,
    m.metadata_revision_id,
    m.market_code,
    m.publication_id,
    m.publication_date,
    m.publication_time,
    m.source_url
FROM {{ source('landing', 'metadata_revisions') }} AS m
INNER JOIN {{ ref('stg_active_batch') }} AS b
    ON m.batch_id = b.batch_id