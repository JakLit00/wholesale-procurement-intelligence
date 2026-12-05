WITH actual AS (
    SELECT
        observation_id,
        COUNT(*) AS observation_count
    FROM {{ ref('int_price_eligibility') }}
    GROUP BY observation_id
)

SELECT
    COALESCE(o.observation_id, a.observation_id) AS observation_id,
    a.observation_count
FROM {{ ref('int_current_observations') }} AS o
FULL OUTER JOIN actual AS a
    ON o.observation_id = a.observation_id
WHERE o.observation_id IS NULL
    OR a.observation_id IS NULL
    OR a.observation_count <> 1