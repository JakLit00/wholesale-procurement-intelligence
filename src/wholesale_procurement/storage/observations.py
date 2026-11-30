from dataclasses import dataclass

import pandas as pd

from wholesale_procurement.quality.quarantine import (
    QualityResult,
    run_data_quality,
)
from wholesale_procurement.standardization.pipeline import (
    standardize_records,
)
from wholesale_procurement.standardization.reference_data import (
    ReferenceData,
)
from wholesale_procurement.standardization.source_records import (
    COMMON_COLUMNS,
)
from wholesale_procurement.versioning.observations import (
    OBSERVATION_IDENTITY_COLUMNS,
)
from wholesale_procurement.versioning.pipeline import (
    VersioningResult,
)


@dataclass
class ObservationDatasets:
    observations: pd.DataFrame
    quarantine: pd.DataFrame
    quality_result: QualityResult


def attach_observation_identity(
    standardized: pd.DataFrame,
    versioned: VersioningResult,
) -> pd.DataFrame:
    source = versioned.observations

    if (
        not standardized.index.is_unique
        or not standardized.index.equals(source.index)
    ):
        raise ValueError("Observation index alignment mismatch.")

    # Verify source values before attaching positional observation identities.
    try:
        pd.testing.assert_frame_equal(
            standardized[COMMON_COLUMNS],
            source[COMMON_COLUMNS],
        )
    except AssertionError as error:
        raise ValueError(
            "Observation source record alignment mismatch."
        ) from error

    identities = source[OBSERVATION_IDENTITY_COLUMNS]

    if (
        identities["observation_id"].isna().any()
        or not identities["observation_id"].is_unique
    ):
        raise ValueError("Invalid observation identities.")

    enriched = pd.concat(
        [
            standardized,
            identities,
        ],
        axis=1,
        verify_integrity=True,
    )

    event_lookup = versioned.extraction_events.set_index(
        "source_snapshot"
    )

    if not event_lookup.index.is_unique:
        raise ValueError("Duplicate extraction snapshot reference.")

    enriched["extraction_event_id"] = (
        enriched["source_snapshot"]
        .map(event_lookup["extraction_event_id"])
        .astype("string")
    )

    if enriched["extraction_event_id"].isna().any():
        raise ValueError("Missing extraction event reference.")

    expected_versions = enriched["source_snapshot"].map(
        event_lookup["publication_version_id"]
    )

    if not enriched["publication_version_id"].eq(
        expected_versions
    ).fillna(False).all():
        raise ValueError("Extraction event version mismatch.")

    return enriched


def prepare_observation_datasets(
    versioned: VersioningResult,
    reference: ReferenceData,
) -> ObservationDatasets:
    standardized = standardize_records(
        versioned.observations[COMMON_COLUMNS],
        reference,
    )

    # Keep the existing Great Expectations contract independent of storage.
    quality = run_data_quality(standardized)

    enriched = attach_observation_identity(
        standardized,
        versioned,
    )

    partition_index = (
        quality.accepted_records.index
        .append(quality.quarantined_records.index)
        .append(quality.excluded_records.index)
    )

    if (
        not partition_index.is_unique
        or set(partition_index) != set(enriched.index)
    ):
        raise ValueError("Quality partition alignment mismatch.")

    observations = enriched.loc[
        quality.accepted_records.index
    ].copy()

    quarantine = enriched.loc[
        quality.quarantined_records.index
    ].copy()

    return ObservationDatasets(
        observations=observations,
        quarantine=quarantine,
        quality_result=quality,
    )