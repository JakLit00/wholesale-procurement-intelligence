SELECT
    observation_id,
    canonical_product_code,
    standard_unit,
    price_eligibility_status
FROM {{ ref('int_price_eligibility') }}
WHERE is_price_eligible = TRUE
    AND (
        mapping_status IS DISTINCT FROM 'mapped'
        OR mapping_confidence IS DISTINCT FROM 'high'
        OR requires_manual_review IS DISTINCT FROM FALSE
        OR NULLIF(TRIM(canonical_product_code), '') IS NULL
        OR price_status IS DISTINCT FROM 'valid'
        OR conversion_status IS NULL
        OR conversion_status NOT IN (
            'converted',
            'converted_with_override'
        )
        OR NULLIF(TRIM(standard_unit), '') IS NULL
        OR standard_price_min_pln IS NULL
        OR standard_price_max_pln IS NULL
        OR standard_price_midpoint_pln IS NULL
        OR standard_price_min_pln <= 0
        OR standard_price_midpoint_pln <= 0
        OR standard_price_max_pln <= 0
        OR standard_price_min_pln > standard_price_midpoint_pln
        OR standard_price_midpoint_pln > standard_price_max_pln
    )