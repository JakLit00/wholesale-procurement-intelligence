SELECT
    e.extraction_event_id,
    e.publication_id,
    e.market_code
FROM {{ ref('stg_extraction_events') }} AS e
INNER JOIN {{ ref('stg_publication_versions') }} AS v
    ON e.publication_version_id = v.publication_version_id
INNER JOIN {{ ref('stg_metadata_revisions') }} AS m
    ON e.metadata_revision_id = m.metadata_revision_id
WHERE e.market_code <> v.market_code
    OR e.market_code <> m.market_code
    OR e.publication_id <> v.publication_id
    OR e.publication_id <> m.publication_id
    OR e.content_hash <> v.content_hash