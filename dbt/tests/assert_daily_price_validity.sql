SELECT
    batch_id,
    market_code,
    publication_date,
    canonical_product_code,
    standard_unit
FROM {{ ref('mart_daily_prices') }}
WHERE observation_count <= 0
    OR publication_count <= 0
    OR publication_count > observation_count
    OR daily_min_price_pln <= 0
    OR daily_avg_price_pln <= 0
    OR daily_max_price_pln <= 0
    OR daily_min_price_pln > daily_avg_price_pln
    OR daily_avg_price_pln > daily_max_price_pln