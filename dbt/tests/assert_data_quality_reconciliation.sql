WITH expected_observations AS (
    SELECT
        batch_id,
        market_code,
        publication_date,
        'accepted' AS processing_status,
        is_price_eligible
    FROM {{ ref('int_price_eligibility') }}

    UNION ALL

    SELECT
        q.batch_id,
        q.market_code,
        p.publication_date,
        'quarantined' AS processing_status,
        FALSE AS is_price_eligible
    FROM {{ ref('stg_quarantine') }} AS q
    INNER JOIN {{ ref('int_current_publications') }} AS p
        ON q.batch_id = p.batch_id
        AND q.market_code = p.market_code
        AND q.publication_id = p.publication_id
        AND q.publication_version_id = p.publication_version_id
),

expected AS (
    SELECT
        batch_id,
        market_code,
        publication_date,
        processing_status,
        is_price_eligible,
        COUNT(*) AS observation_count
    FROM expected_observations
    GROUP BY ALL
),

actual AS (
    SELECT
        batch_id,
        market_code,
        publication_date,
        processing_status,
        is_price_eligible,
        SUM(observation_count) AS observation_count
    FROM {{ ref('mart_data_quality') }}
    GROUP BY ALL
)

SELECT
    COALESCE(e.batch_id, a.batch_id) AS batch_id,
    COALESCE(e.market_code, a.market_code) AS market_code,
    COALESCE(e.publication_date, a.publication_date) AS publication_date,
    COALESCE(e.processing_status, a.processing_status) AS processing_status,
    COALESCE(e.is_price_eligible, a.is_price_eligible) AS is_price_eligible,
    e.observation_count AS expected_count,
    a.observation_count AS actual_count
FROM expected AS e
FULL OUTER JOIN actual AS a
    ON e.batch_id = a.batch_id
    AND e.market_code = a.market_code
    AND e.publication_date = a.publication_date
    AND e.processing_status = a.processing_status
    AND e.is_price_eligible = a.is_price_eligible
WHERE e.observation_count IS DISTINCT FROM a.observation_count