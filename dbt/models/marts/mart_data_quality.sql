WITH quality_observations AS (
    SELECT
        batch_id,
        market_code,
        publication_date,
        CASE
            WHEN mapping_status = 'mapped'
                THEN COALESCE(NULLIF(TRIM(canonical_product_code), ''), '__unknown__')
            ELSE '__unknown__'
        END AS canonical_product_code,
        mapping_status,
        mapping_confidence,
        requires_manual_review,
        price_status,
        price_issue,
        unit_mapping_status,
        conversion_status,
        price_eligibility_status,
        is_price_eligible,
        'accepted' AS processing_status
    FROM {{ ref('int_price_eligibility') }}

    UNION ALL

    SELECT
        q.batch_id,
        q.market_code,
        p.publication_date,
        CASE
            WHEN q.mapping_status = 'mapped'
                THEN COALESCE(NULLIF(TRIM(q.canonical_product_code), ''), '__unknown__')
            ELSE '__unknown__'
        END AS canonical_product_code,
        q.mapping_status,
        q.mapping_confidence,
        q.requires_manual_review,
        q.price_status,
        q.price_issue,
        q.unit_mapping_status,
        q.conversion_status,
        'quarantined' AS price_eligibility_status,
        FALSE AS is_price_eligible,
        'quarantined' AS processing_status
    FROM {{ ref('stg_quarantine') }} AS q
    INNER JOIN {{ ref('int_current_publications') }} AS p
        ON q.batch_id = p.batch_id
        AND q.market_code = p.market_code
        AND q.publication_id = p.publication_id
        AND q.publication_version_id = p.publication_version_id
)

SELECT
    batch_id,
    market_code,
    publication_date,
    canonical_product_code,
    mapping_status,
    mapping_confidence,
    requires_manual_review,
    price_status,
    price_issue,
    unit_mapping_status,
    conversion_status,
    price_eligibility_status,
    is_price_eligible,
    processing_status,
    COUNT(*) AS observation_count
FROM quality_observations
GROUP BY ALL