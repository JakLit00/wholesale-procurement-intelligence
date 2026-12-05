SELECT
    v.batch_id,
    v.publication_version_id,
    v.market_code,
    v.publication_id,
    v.content_hash
FROM {{ source('landing', 'publication_versions') }} AS v
INNER JOIN {{ ref('stg_active_batch') }} AS b
    ON v.batch_id = b.batch_id