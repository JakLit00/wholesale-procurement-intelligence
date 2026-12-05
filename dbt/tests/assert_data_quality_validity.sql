SELECT
    batch_id,
    market_code,
    publication_date,
    canonical_product_code,
    processing_status,
    price_eligibility_status,
    observation_count
FROM {{ ref('mart_data_quality') }}
WHERE observation_count <= 0
    OR price_eligibility_status IS NULL
    OR is_price_eligible IS DISTINCT FROM (
        price_eligibility_status = 'eligible'
    )
    OR (
        processing_status = 'quarantined'
        AND price_eligibility_status IS DISTINCT FROM 'quarantined'
    )
    OR (
        processing_status = 'accepted'
        AND price_eligibility_status = 'quarantined'
    )