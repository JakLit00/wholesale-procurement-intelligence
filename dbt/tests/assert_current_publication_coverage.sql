WITH expected AS (
    SELECT DISTINCT
        market_code,
        publication_id
    FROM {{ ref('stg_extraction_events') }}
),

actual AS (
    SELECT
        market_code,
        publication_id,
        COUNT(*) AS publication_count
    FROM {{ ref('int_current_publications') }}
    GROUP BY market_code, publication_id
)

SELECT
    COALESCE(e.market_code, a.market_code) AS market_code,
    COALESCE(e.publication_id, a.publication_id) AS publication_id,
    a.publication_count
FROM expected AS e
FULL OUTER JOIN actual AS a
    ON e.market_code = a.market_code
    AND e.publication_id = a.publication_id
WHERE e.publication_id IS NULL
    OR a.publication_id IS NULL
    OR a.publication_count <> 1