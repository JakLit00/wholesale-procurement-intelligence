SELECT
    market_code,
    market_name,
    city,
    voivodeship,
    country_code
FROM {{ ref('market_reference') }}