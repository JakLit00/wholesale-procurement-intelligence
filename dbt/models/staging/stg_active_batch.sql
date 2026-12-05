SELECT
    pipeline_name,
    batch_id,
    activated_at
FROM {{ source('ops', 'active_batch') }}
WHERE pipeline_name = 'wholesale_procurement'