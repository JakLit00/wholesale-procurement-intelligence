SELECT
    observation_id,
    canonical_product_code,
    price_eligibility_status
FROM {{ ref('int_price_eligibility') }}
WHERE mapping_status = 'mapped'
    AND mapping_confidence = 'high'
    AND requires_manual_review = FALSE
    AND NULLIF(TRIM(canonical_product_code), '') IS NOT NULL
    AND price_status = 'valid'
    AND conversion_status IN (
        'converted',
        'converted_with_override'
    )
    AND NULLIF(TRIM(standard_unit), '') IS NOT NULL
    AND standard_price_min_pln > 0
    AND standard_price_midpoint_pln > 0
    AND standard_price_max_pln > 0
    AND standard_price_min_pln <= standard_price_midpoint_pln
    AND standard_price_midpoint_pln <= standard_price_max_pln
    AND is_price_eligible IS DISTINCT FROM TRUE