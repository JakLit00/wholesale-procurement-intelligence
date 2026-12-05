WITH classified AS (
    SELECT
        o.*,
        CASE
            WHEN mapping_status IS DISTINCT FROM 'mapped'
                OR NULLIF(TRIM(canonical_product_code), '') IS NULL
                THEN 'unmapped_product'

            WHEN mapping_confidence IS DISTINCT FROM 'high'
                OR requires_manual_review IS DISTINCT FROM FALSE
                THEN 'product_review_required'

            WHEN price_status IS DISTINCT FROM 'valid'
                THEN 'price_unavailable'

            WHEN conversion_status IS NULL
                OR conversion_status NOT IN (
                    'converted',
                    'converted_with_override'
                )
                OR NULLIF(TRIM(standard_unit), '') IS NULL
                THEN 'unit_unresolved'

            WHEN standard_price_min_pln IS NULL
                OR standard_price_max_pln IS NULL
                OR standard_price_midpoint_pln IS NULL
                OR standard_price_min_pln <= 0
                OR standard_price_max_pln <= 0
                OR standard_price_midpoint_pln <= 0
                OR standard_price_min_pln > standard_price_midpoint_pln
                OR standard_price_midpoint_pln > standard_price_max_pln
                THEN 'invalid_standard_price'

            ELSE 'eligible'
        END AS price_eligibility_status
    FROM {{ ref('int_current_observations') }} AS o
)

SELECT
    c.*,
    price_eligibility_status = 'eligible' AS is_price_eligible
FROM classified AS c