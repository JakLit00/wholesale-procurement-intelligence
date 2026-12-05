SELECT
    MIN(calendar_date) AS start_date,
    MAX(calendar_date) AS end_date,
    COUNT(*) AS actual_days,
    DATEDIFF(
        'DAY',
        MIN(calendar_date),
        MAX(calendar_date)
    ) + 1 AS expected_days
FROM {{ ref('dim_date') }}
HAVING COUNT(*) = 0
    OR COUNT(*) <> DATEDIFF(
        'DAY',
        MIN(calendar_date),
        MAX(calendar_date)
    ) + 1