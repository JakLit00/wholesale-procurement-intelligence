WITH expected AS (
    SELECT
        o.observation_id
    FROM {{ ref('stg_observations') }} AS o
    INNER JOIN {{ ref('int_current_publications') }} AS p
        ON o.batch_id = p.batch_id
        AND o.market_code = p.market_code
        AND o.publication_id = p.publication_id
        AND o.publication_version_id = p.publication_version_id
),

actual AS (
    SELECT
        observation_id,
        COUNT(*) AS observation_count
    FROM {{ ref('int_current_observations') }}
    GROUP BY observation_id
)

SELECT
    COALESCE(e.observation_id, a.observation_id) AS observation_id,
    a.observation_count
FROM expected AS e
FULL OUTER JOIN actual AS a
    ON e.observation_id = a.observation_id
WHERE e.observation_id IS NULL
    OR a.observation_id IS NULL
    OR a.observation_count <> 1