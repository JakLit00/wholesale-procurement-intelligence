WITH publication_prices AS (
    SELECT
        batch_id,
        market_code,
        publication_date,
        publication_id,
        canonical_product_code,
        standard_unit,
        COUNT(*) AS observation_count,
        MIN(standard_price_min_pln) AS min_price_pln,
        MAX(standard_price_max_pln) AS max_price_pln,
        AVG(standard_price_midpoint_pln) AS avg_price_pln
    FROM {{ ref('fct_price_observations') }}
    GROUP BY
        batch_id,
        market_code,
        publication_date,
        publication_id,
        canonical_product_code,
        standard_unit
)

SELECT
    batch_id,
    market_code,
    publication_date,
    canonical_product_code,
    standard_unit,
    SUM(observation_count) AS observation_count,
    COUNT(*) AS publication_count,
    MIN(min_price_pln) AS daily_min_price_pln,
    MAX(max_price_pln) AS daily_max_price_pln,
    AVG(avg_price_pln) AS daily_avg_price_pln
FROM publication_prices
GROUP BY
    batch_id,
    market_code,
    publication_date,
    canonical_product_code,
    standard_unit