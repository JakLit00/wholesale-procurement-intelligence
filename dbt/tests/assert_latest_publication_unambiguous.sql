WITH latest_extractions AS (
    SELECT
        market_code,
        publication_id,
        MAX(extracted_at) AS latest_extracted_at
    FROM {{ ref('stg_extraction_events') }}
    GROUP BY market_code, publication_id
)

SELECT
    e.market_code,
    e.publication_id,
    e.extracted_at,
    COUNT(DISTINCT e.publication_version_id) AS version_count,
    COUNT(DISTINCT e.metadata_revision_id) AS revision_count
FROM {{ ref('stg_extraction_events') }} AS e
INNER JOIN latest_extractions AS l
    ON e.market_code = l.market_code
    AND e.publication_id = l.publication_id
    AND e.extracted_at = l.latest_extracted_at
GROUP BY
    e.market_code,
    e.publication_id,
    e.extracted_at
HAVING COUNT(DISTINCT e.publication_version_id) > 1
    OR COUNT(DISTINCT e.metadata_revision_id) > 1