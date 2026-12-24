"""Local model artifact and metadata persistence for Isolation Forest models.

Artifacts are stored as two files inside a caller-provided directory:

- ``model.joblib``: the fitted scikit-learn ``IsolationForest`` estimator.
- ``metadata.json``: versioned metadata describing feature order, training
  configuration, training row count, library versions, and a SHA-256 checksum
  of the model file.

Model artifacts use joblib/pickle serialization, which is not safe for
untrusted input. Only load artifacts that were created locally or come from a
trusted source. Evaluation labels and model predictions are not stored here.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import tempfile
from dataclasses import dataclass
from pathlib import Path

import joblib
import sklearn
from sklearn.ensemble import IsolationForest

from src.features.engineering import APPROVED_FEATURE_COLUMNS
from src.models.isolation_forest import (
    IsolationForestConfig,
    TrainedIsolationForest,
)

ARTIFACT_SCHEMA_VERSION = 1
MODEL_FILENAME = "model.joblib"
METADATA_FILENAME = "metadata.json"
_MODEL_TYPE = "IsolationForest"
_CONFIG_KEYS = frozenset(
    ("n_estimators", "max_samples", "contamination", "random_state")
)
_METADATA_KEYS = frozenset(
    (
        "schema_version",
        "model_type",
        "scikit_learn_version",
        "python_version",
        "feature_names",
        "config",
        "training_row_count",
        "model_file",
        "model_sha256",
    )
)


class ModelArtifactError(ValueError):
    """Raised when a model artifact cannot be saved, read, or validated."""


@dataclass(frozen=True, slots=True)
class ModelArtifactMetadata:
    """Validated metadata stored alongside a persisted model artifact."""

    schema_version: int
    model_type: str
    scikit_learn_version: str
    python_version: str
    feature_names: tuple[str, ...]
    config: IsolationForestConfig
    training_row_count: int
    model_file: str
    model_sha256: str

    def __post_init__(self) -> None:
        if (
            isinstance(self.schema_version, bool)
            or not isinstance(self.schema_version, int)
            or self.schema_version != ARTIFACT_SCHEMA_VERSION
        ):
            raise ValueError(
                "schema_version must equal the supported artifact schema "
                f"version ({ARTIFACT_SCHEMA_VERSION})"
            )
        if self.model_type != _MODEL_TYPE:
            raise ValueError(f"model_type must be {_MODEL_TYPE!r}")
        for name, value in (
            ("scikit_learn_version", self.scikit_learn_version),
            ("python_version", self.python_version),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
        if self.feature_names != APPROVED_FEATURE_COLUMNS:
            raise ValueError(
                "feature_names must match APPROVED_FEATURE_COLUMNS exactly"
            )
        if not isinstance(self.config, IsolationForestConfig):
            raise TypeError("config must be an IsolationForestConfig")
        if (
            isinstance(self.training_row_count, bool)
            or not isinstance(self.training_row_count, int)
            or self.training_row_count < 1
        ):
            raise ValueError("training_row_count must be an integer of at least 1")
        if self.model_file != MODEL_FILENAME:
            raise ValueError(f"model_file must be {MODEL_FILENAME!r}")
        if not isinstance(self.model_sha256, str) or len(self.model_sha256) != 64:
            raise ValueError("model_sha256 must be a 64-character hex digest")
        if any(character not in "0123456789abcdef" for character in self.model_sha256):
            raise ValueError("model_sha256 must be a lowercase hex digest")

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-serializable representation of the metadata."""
        return {
            "schema_version": self.schema_version,
            "model_type": self.model_type,
            "scikit_learn_version": self.scikit_learn_version,
            "python_version": self.python_version,
            "feature_names": list(self.feature_names),
            "config": {
                "n_estimators": self.config.n_estimators,
                "max_samples": self.config.max_samples,
                "contamination": self.config.contamination,
                "random_state": self.config.random_state,
            },
            "training_row_count": self.training_row_count,
            "model_file": self.model_file,
            "model_sha256": self.model_sha256,
        }


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _artifact_directory(artifact_dir: str | os.PathLike[str]) -> Path:
    try:
        path = Path(artifact_dir)
    except TypeError:
        raise TypeError("artifact_dir must be a path-like value") from None
    if not str(path).strip():
        raise ValueError("artifact_dir must not be empty")
    return path


def _metadata_from_dict(data: object) -> ModelArtifactMetadata:
    if not isinstance(data, dict):
        raise ModelArtifactError("artifact metadata must be a JSON object")
    keys = set(data)
    missing = sorted(_METADATA_KEYS - keys)
    if missing:
        raise ModelArtifactError(
            f"artifact metadata is missing required fields: {', '.join(missing)}"
        )
    unexpected = sorted(keys - _METADATA_KEYS)
    if unexpected:
        raise ModelArtifactError(
            f"artifact metadata has unexpected fields: {', '.join(unexpected)}"
        )
    schema_version = data["schema_version"]
    if schema_version != ARTIFACT_SCHEMA_VERSION:
        raise ModelArtifactError(
            "unsupported artifact schema version "
            f"{schema_version!r}; expected {ARTIFACT_SCHEMA_VERSION}"
        )
    config_data = data["config"]
    if not isinstance(config_data, dict):
        raise ModelArtifactError("artifact metadata config must be a JSON object")
    config_keys = set(config_data)
    if config_keys != _CONFIG_KEYS:
        missing_config = sorted(_CONFIG_KEYS - config_keys)
        unexpected_config = sorted(config_keys - _CONFIG_KEYS)
        details: list[str] = []
        if missing_config:
            details.append(f"missing {', '.join(missing_config)}")
        if unexpected_config:
            details.append(f"unexpected {', '.join(unexpected_config)}")
        raise ModelArtifactError(
            "artifact metadata config is invalid: " + "; ".join(details)
        )
    try:
        config = IsolationForestConfig(**config_data)
    except (TypeError, ValueError) as exc:
        raise ModelArtifactError(f"artifact metadata config is invalid: {exc}") from exc
    feature_names = data["feature_names"]
    if not isinstance(feature_names, list):
        raise ModelArtifactError("artifact metadata feature_names must be a list")
    try:
        metadata = ModelArtifactMetadata(
            schema_version=schema_version,
            model_type=data["model_type"],
            scikit_learn_version=data["scikit_learn_version"],
            python_version=data["python_version"],
            feature_names=tuple(feature_names),
            config=config,
            training_row_count=data["training_row_count"],
            model_file=data["model_file"],
            model_sha256=data["model_sha256"],
        )
    except (TypeError, ValueError) as exc:
        raise ModelArtifactError(f"invalid artifact metadata: {exc}") from exc
    return metadata


def _read_metadata_file(metadata_path: Path) -> ModelArtifactMetadata:
    if not metadata_path.is_file():
        raise ModelArtifactError(
            f"artifact metadata file was not found: {METADATA_FILENAME}"
        )
    try:
        raw_text = metadata_path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ModelArtifactError(f"artifact metadata could not be read: {exc}") from exc
    return _metadata_from_dict(data)


def save_isolation_forest_artifact(
    model: TrainedIsolationForest,
    artifact_dir: str | os.PathLike[str],
) -> ModelArtifactMetadata:
    """Persist a trained model and its validated metadata to a directory.

    The fitted estimator is written to ``model.joblib`` and metadata to
    ``metadata.json``. The model file is checksummed so later loading can detect
    corruption or mismatches. Existing artifact files in the directory are
    replaced only after the new files are written successfully.
    """
    if not isinstance(model, TrainedIsolationForest):
        raise TypeError("model must be a TrainedIsolationForest")
    path = _artifact_directory(artifact_dir)
    if path.exists() and not path.is_dir():
        raise ModelArtifactError("artifact_dir exists and is not a directory")
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ModelArtifactError(f"artifact directory could not be created: {exc}") from exc

    model_path = path / MODEL_FILENAME
    metadata_path = path / METADATA_FILENAME
    temporary_paths: list[Path] = []
    try:
        with tempfile.NamedTemporaryFile(
            dir=path, prefix=".model-", suffix=".tmp", delete=False
        ) as model_handle:
            temporary_model = Path(model_handle.name)
        temporary_paths.append(temporary_model)
        joblib.dump(model.estimator, temporary_model)

        checksum = _sha256_file(temporary_model)
        metadata = ModelArtifactMetadata(
            schema_version=ARTIFACT_SCHEMA_VERSION,
            model_type=_MODEL_TYPE,
            scikit_learn_version=sklearn.__version__,
            python_version=platform.python_version(),
            feature_names=model.feature_names,
            config=model.config,
            training_row_count=model.training_row_count,
            model_file=MODEL_FILENAME,
            model_sha256=checksum,
        )
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path,
            prefix=".metadata-",
            suffix=".tmp",
            delete=False,
        ) as metadata_handle:
            temporary_metadata = Path(metadata_handle.name)
        temporary_paths.append(temporary_metadata)
        temporary_metadata.write_text(
            json.dumps(metadata.to_dict(), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

        os.replace(temporary_model, model_path)
        temporary_paths.remove(temporary_model)
        os.replace(temporary_metadata, metadata_path)
        temporary_paths.remove(temporary_metadata)
        return metadata
    except OSError as exc:
        raise ModelArtifactError(f"model artifact could not be saved: {exc}") from exc
    finally:
        for temporary_path in temporary_paths:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass


def load_model_artifact_metadata(
    artifact_dir: str | os.PathLike[str],
) -> ModelArtifactMetadata:
    """Read and validate the metadata file for a saved model artifact."""
    path = _artifact_directory(artifact_dir)
    if not path.is_dir():
        raise ModelArtifactError("artifact_dir does not exist or is not a directory")
    return _read_metadata_file(path / METADATA_FILENAME)


def load_isolation_forest_artifact(
    artifact_dir: str | os.PathLike[str],
) -> TrainedIsolationForest:
    """Restore a validated trained model from a local artifact directory.

    Metadata is validated, the model file checksum is checked, and the restored
    scikit-learn estimator must match the recorded feature order, configuration,
    and fitted state. Only load artifacts from trusted local sources because
    joblib deserialization can execute arbitrary code.
    """
    path = _artifact_directory(artifact_dir)
    if not path.is_dir():
        raise ModelArtifactError("artifact_dir does not exist or is not a directory")
    metadata = _read_metadata_file(path / METADATA_FILENAME)
    model_path = path / metadata.model_file
    if not model_path.is_file():
        raise ModelArtifactError(f"model artifact file was not found: {metadata.model_file}")
    try:
        actual_checksum = _sha256_file(model_path)
    except OSError as exc:
        raise ModelArtifactError(f"model artifact could not be read: {exc}") from exc
    if actual_checksum != metadata.model_sha256:
        raise ModelArtifactError(
            "model artifact checksum does not match metadata; the file may be corrupted"
        )
    try:
        estimator = joblib.load(model_path)
    except Exception as exc:
        raise ModelArtifactError(
            f"model artifact could not be loaded: {exc}"
        ) from exc
    if not isinstance(estimator, IsolationForest):
        raise ModelArtifactError(
            "model artifact does not contain a scikit-learn IsolationForest"
        )
    try:
        params = estimator.get_params()
    except Exception as exc:
        raise ModelArtifactError(
            f"model artifact parameters could not be validated: {exc}"
        ) from exc
    expected_params = {
        "n_estimators": metadata.config.n_estimators,
        "max_samples": metadata.config.max_samples,
        "contamination": metadata.config.contamination,
        "random_state": metadata.config.random_state,
        "n_jobs": 1,
    }
    mismatched = [
        key
        for key, expected in expected_params.items()
        if params.get(key) != expected
    ]
    if mismatched:
        raise ModelArtifactError(
            "model artifact does not match metadata for: "
            + ", ".join(sorted(mismatched))
        )
    if getattr(estimator, "n_features_in_", None) != len(metadata.feature_names):
        raise ModelArtifactError(
            "model artifact feature count does not match metadata feature_names"
        )
    try:
        return TrainedIsolationForest(
            estimator=estimator,
            feature_names=metadata.feature_names,
            config=metadata.config,
            training_row_count=metadata.training_row_count,
        )
    except (TypeError, ValueError) as exc:
        raise ModelArtifactError(f"loaded model artifact is invalid: {exc}") from exc


__all__ = [
    "ARTIFACT_SCHEMA_VERSION",
    "METADATA_FILENAME",
    "MODEL_FILENAME",
    "ModelArtifactError",
    "ModelArtifactMetadata",
    "load_isolation_forest_artifact",
    "load_model_artifact_metadata",
    "save_isolation_forest_artifact",
]
