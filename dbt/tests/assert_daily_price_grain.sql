SELECT
    batch_id,
    market_code,
    publication_date,
    canonical_product_code,
    standard_unit,
    COUNT(*) AS row_count
FROM {{ ref('mart_daily_prices') }}
GROUP BY
    batch_id,
    market_code,
    publication_date,
    canonical_product_code,
    standard_unit
HAVING COUNT(*) > 1