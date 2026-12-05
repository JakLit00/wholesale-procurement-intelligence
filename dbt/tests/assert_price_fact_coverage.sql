WITH expected AS (
    SELECT
        batch_id,
        observation_id
    FROM {{ ref('int_price_eligibility') }}
    WHERE is_price_eligible = TRUE
),

actual AS (
    SELECT
        batch_id,
        observation_id,
        COUNT(*) AS observation_count
    FROM {{ ref('fct_price_observations') }}
    GROUP BY
        batch_id,
        observation_id
)

SELECT
    COALESCE(e.batch_id, a.batch_id) AS batch_id,
    COALESCE(e.observation_id, a.observation_id) AS observation_id,
    a.observation_count
FROM expected AS e
FULL OUTER JOIN actual AS a
    ON e.batch_id = a.batch_id
    AND e.observation_id = a.observation_id
WHERE e.observation_id IS NULL
    OR a.observation_id IS NULL
    OR a.observation_count <> 1