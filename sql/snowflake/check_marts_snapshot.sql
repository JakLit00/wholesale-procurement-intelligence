WITH active_batch AS (
    SELECT
        COUNT(*) AS active_batch_count,
        MIN(batch_id) AS batch_id
    FROM OPS.ACTIVE_BATCH
    WHERE pipeline_name = 'wholesale_procurement'
),

fact_check AS (
    SELECT
        COUNT(*) AS observation_count,
        COUNT(*) - COUNT(
            CASE WHEN f.batch_id = a.batch_id THEN 1 END
        ) AS mismatched_rows
    FROM MARTS.FCT_PRICE_OBSERVATIONS AS f
    CROSS JOIN active_batch AS a
),

daily_check AS (
    SELECT
        COUNT(*) AS row_count,
        COALESCE(SUM(d.observation_count), 0) AS observation_count,
        COUNT(*) - COUNT(
            CASE WHEN d.batch_id = a.batch_id THEN 1 END
        ) AS mismatched_rows
    FROM MARTS.MART_DAILY_PRICES AS d
    CROSS JOIN active_batch AS a
),

quality_check AS (
    SELECT
        COALESCE(SUM(q.observation_count), 0) AS total_observations,
        COALESCE(SUM(
            CASE
                WHEN q.is_price_eligible = TRUE
                    AND q.processing_status = 'accepted'
                THEN q.observation_count
                ELSE 0
            END
        ), 0) AS eligible_observations,
        COUNT(*) - COUNT(
            CASE WHEN q.batch_id = a.batch_id THEN 1 END
        ) AS mismatched_rows
    FROM MARTS.MART_DATA_QUALITY AS q
    CROSS JOIN active_batch AS a
)

SELECT
    a.batch_id AS active_batch_id,
    a.active_batch_count,
    f.observation_count AS fact_observations,
    d.row_count AS daily_rows,
    d.observation_count AS daily_observations,
    q.total_observations AS quality_total_observations,
    q.eligible_observations AS quality_eligible_observations,
    f.mismatched_rows AS fact_mismatched_rows,
    d.mismatched_rows AS daily_mismatched_rows,
    q.mismatched_rows AS quality_mismatched_rows,
    CASE
        WHEN a.active_batch_count = 1
            AND a.batch_id IS NOT NULL
            AND f.mismatched_rows = 0
            AND d.mismatched_rows = 0
            AND q.mismatched_rows = 0
            AND f.observation_count = d.observation_count
            AND f.observation_count = q.eligible_observations
            AND q.total_observations > 0
        THEN 'PASS'
        ELSE 'FAIL'
    END AS snapshot_status
FROM active_batch AS a
CROSS JOIN fact_check AS f
CROSS JOIN daily_check AS d
CROSS JOIN quality_check AS q;