WITH RECURSIVE date_bounds AS (
    SELECT
        DATE_TRUNC('YEAR', MIN(publication_date))::DATE AS start_date,
        LAST_DAY(MAX(publication_date), 'YEAR') AS end_date
    FROM {{ ref('int_current_publications') }}
),

calendar (calendar_date, end_date) AS (
    SELECT
        start_date,
        end_date
    FROM date_bounds
    WHERE start_date IS NOT NULL

    UNION ALL

    SELECT
        DATEADD('DAY', 1, calendar_date),
        end_date
    FROM calendar
    WHERE calendar_date < end_date
)

SELECT
    calendar_date,
    YEAR(calendar_date) AS calendar_year,
    QUARTER(calendar_date) AS calendar_quarter,
    MONTH(calendar_date) AS calendar_month,
    DAY(calendar_date) AS day_of_month,
    DAYOFWEEKISO(calendar_date) AS day_of_week,
    WEEKISO(calendar_date) AS iso_week,
    YEAROFWEEKISO(calendar_date) AS iso_week_year,
    DATE_TRUNC('MONTH', calendar_date)::DATE AS month_start_date
FROM calendar