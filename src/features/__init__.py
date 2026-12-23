"""Feature engineering utilities for SentinelLens."""

from src.features.engineering import (
    APPROVED_FEATURE_COLUMNS,
    EXCLUDED_FIELDS,
    FeatureIssue,
    FeatureMatrix,
    FeaturePreparationError,
    TelemetryRecord,
    prepare_feature_matrix,
)
from src.features.splitting import split_feature_matrix

__all__ = [
    "APPROVED_FEATURE_COLUMNS",
    "EXCLUDED_FIELDS",
    "FeatureIssue",
    "FeatureMatrix",
    "FeaturePreparationError",
    "TelemetryRecord",
    "prepare_feature_matrix",
    "split_feature_matrix",
]
