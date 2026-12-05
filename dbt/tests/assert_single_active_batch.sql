SELECT
    COUNT(*) AS active_batch_count
FROM {{ ref('stg_active_batch') }}
HAVING COUNT(*) <> 1