WITH all_observations AS (
    SELECT
        observation_id,
        extraction_event_id,
        publication_version_id,
        publication_id,
        market_code
    FROM {{ ref('stg_observations') }}

    UNION ALL

    SELECT
        observation_id,
        extraction_event_id,
        publication_version_id,
        publication_id,
        market_code
    FROM {{ ref('stg_quarantine') }}
)
SELECT
    o.observation_id,
    o.extraction_event_id
FROM all_observations AS o
INNER JOIN {{ ref('stg_extraction_events') }} AS e
    ON o.extraction_event_id = e.extraction_event_id
WHERE o.publication_version_id <> e.publication_version_id
    OR o.publication_id <> e.publication_id
    OR o.market_code <> e.market_code