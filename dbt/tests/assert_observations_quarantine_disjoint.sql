SELECT
    o.batch_id,
    o.observation_id
FROM {{ ref('stg_observations') }} AS o
INNER JOIN {{ ref('stg_quarantine') }} AS q
    ON o.batch_id = q.batch_id
    AND o.observation_id = q.observation_id