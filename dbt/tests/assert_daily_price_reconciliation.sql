WITH publication_prices AS (
    SELECT
        batch_id,
        market_code,
        publication_date,
        canonical_product_code,
        standard_unit,
        publication_id,
        COUNT(*) AS observation_count,
        MIN(standard_price_min_pln) AS min_price,
        MAX(standard_price_max_pln) AS max_price,
        AVG(standard_price_midpoint_pln) AS avg_price
    FROM {{ ref('fct_price_observations') }}
    GROUP BY ALL
),

expected AS (
    SELECT
        batch_id,
        market_code,
        publication_date,
        canonical_product_code,
        standard_unit,
        SUM(observation_count) AS observation_count,
        COUNT(*) AS publication_count,
        MIN(min_price) AS daily_min_price_pln,
        MAX(max_price) AS daily_max_price_pln,
        AVG(avg_price) AS daily_avg_price_pln
    FROM publication_prices
    GROUP BY
        batch_id,
        market_code,
        publication_date,
        canonical_product_code,
        standard_unit
)

SELECT
    COALESCE(e.batch_id, a.batch_id) AS batch_id,
    COALESCE(e.market_code, a.market_code) AS market_code,
    COALESCE(e.publication_date, a.publication_date) AS publication_date,
    COALESCE(e.canonical_product_code, a.canonical_product_code)
        AS canonical_product_code,
    COALESCE(e.standard_unit, a.standard_unit) AS standard_unit
FROM expected AS e
FULL OUTER JOIN {{ ref('mart_daily_prices') }} AS a
    ON e.batch_id = a.batch_id
    AND e.market_code = a.market_code
    AND e.publication_date = a.publication_date
    AND e.canonical_product_code = a.canonical_product_code
    AND e.standard_unit = a.standard_unit
WHERE e.batch_id IS NULL
    OR a.batch_id IS NULL
    OR e.observation_count IS DISTINCT FROM a.observation_count
    OR e.publication_count IS DISTINCT FROM a.publication_count
    OR e.daily_min_price_pln IS DISTINCT FROM a.daily_min_price_pln
    OR e.daily_max_price_pln IS DISTINCT FROM a.daily_max_price_pln
    OR e.daily_avg_price_pln IS DISTINCT FROM a.daily_avg_price_pln