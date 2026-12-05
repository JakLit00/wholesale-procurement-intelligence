SELECT
    observation_id,
    price_eligibility_status,
    is_price_eligible
FROM {{ ref('int_price_eligibility') }}
WHERE price_eligibility_status IS NULL
    OR is_price_eligible IS DISTINCT FROM (
        price_eligibility_status = 'eligible'
    )