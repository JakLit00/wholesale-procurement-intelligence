WITH product_attributes AS (
    SELECT
        canonical_product_code,
        canonical_product_name_pl,
        canonical_product_name_en,
        product_category,
        product_family,
        product_variety
    FROM {{ ref('int_price_eligibility') }}
    WHERE mapping_status = 'mapped'
        AND NULLIF(TRIM(canonical_product_code), '') IS NOT NULL

    UNION

    SELECT
        q.canonical_product_code,
        q.canonical_product_name_pl,
        q.canonical_product_name_en,
        q.product_category,
        q.product_family,
        q.product_variety
    FROM {{ ref('stg_quarantine') }} AS q
    INNER JOIN {{ ref('int_current_publications') }} AS p
        ON q.batch_id = p.batch_id
        AND q.market_code = p.market_code
        AND q.publication_id = p.publication_id
        AND q.publication_version_id = p.publication_version_id
    WHERE q.mapping_status = 'mapped'
        AND NULLIF(TRIM(q.canonical_product_code), '') IS NOT NULL
)

SELECT
    canonical_product_code,
    canonical_product_name_pl,
    canonical_product_name_en,
    product_category,
    product_family,
    product_variety
FROM product_attributes

UNION ALL

SELECT
    '__unknown__',
    'Produkt niezmapowany',
    'Unmapped product',
    'Unknown',
    'Unknown',
    NULL