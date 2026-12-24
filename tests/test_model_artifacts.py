"""Tests for Isolation Forest model artifact and metadata persistence."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import joblib
import pytest
from sklearn.ensemble import IsolationForest

from src.data.generate import generate_dataset
from src.features import (
    APPROVED_FEATURE_COLUMNS,
    FeatureMatrix,
    prepare_feature_matrix,
    split_feature_matrix,
)
from src.models import (
    ARTIFACT_SCHEMA_VERSION,
    METADATA_FILENAME,
    MODEL_FILENAME,
    IsolationForestConfig,
    ModelArtifactError,
    ModelArtifactMetadata,
    TrainedIsolationForest,
    load_isolation_forest_artifact,
    load_model_artifact_metadata,
    predict_isolation_forest,
    save_isolation_forest_artifact,
    train_isolation_forest,
)


def _matrix(
    row_count: int,
    *,
    prefix: str = "EVT-M",
    offset: int = 0,
) -> FeatureMatrix:
    return FeatureMatrix(
        feature_names=APPROVED_FEATURE_COLUMNS,
        rows=tuple(
            (
                120.0 + offset + index,
                float((offset + index) % 4),
                350 + offset + index,
                45.0 + (index % 5),
                55.0 + (index % 7),
            )
            for index in range(row_count)
        ),
        event_ids=tuple(f"{prefix}-{index:03d}" for index in range(row_count)),
    )


def _trained_model(
    config: IsolationForestConfig | None = None,
) -> TrainedIsolationForest:
    return train_isolation_forest(
        _matrix(80),
        config
        or IsolationForestConfig(
            n_estimators=20,
            max_samples="auto",
            contamination="auto",
            random_state=42,
        ),
    )


def _metadata_path(artifact_dir: Path) -> Path:
    return artifact_dir / METADATA_FILENAME


def _read_metadata_file(artifact_dir: Path) -> dict[str, object]:
    return json.loads(_metadata_path(artifact_dir).read_text(encoding="utf-8"))


def _write_metadata_file(
    artifact_dir: Path, data: dict[str, object]
) -> None:
    _metadata_path(artifact_dir).write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _update_model_checksum(artifact_dir: Path, data: dict[str, object]) -> None:
    model_path = artifact_dir / MODEL_FILENAME
    data["model_sha256"] = hashlib.sha256(model_path.read_bytes()).hexdigest()


def test_artifact_roundtrip_restores_model_metadata_and_predictions(
    tmp_path: Path,
) -> None:
    model = _trained_model()
    prediction_matrix = _matrix(12, prefix="EVT-P")
    expected_predictions = predict_isolation_forest(model, prediction_matrix)

    saved_metadata = save_isolation_forest_artifact(model, tmp_path)
    loaded = load_isolation_forest_artifact(tmp_path)

    assert isinstance(loaded, TrainedIsolationForest)
    assert loaded.feature_names == model.feature_names
    assert loaded.config == model.config
    assert loaded.training_row_count == model.training_row_count == 80
    assert saved_metadata.scikit_learn_version
    assert saved_metadata.python_version
    assert saved_metadata.schema_version == ARTIFACT_SCHEMA_VERSION
    assert predict_isolation_forest(loaded, prediction_matrix) == expected_predictions


def test_save_writes_only_model_and_metadata_files(tmp_path: Path) -> None:
    model = _trained_model()
    artifact_dir = tmp_path / "nested" / "model-artifact"

    save_isolation_forest_artifact(model, artifact_dir)

    assert sorted(path.name for path in artifact_dir.iterdir()) == [
        METADATA_FILENAME,
        MODEL_FILENAME,
    ]
    assert (artifact_dir / MODEL_FILENAME).stat().st_size > 0
    assert isinstance(_read_metadata_file(artifact_dir), dict)


def test_saved_metadata_contains_expected_fields_and_checksum(
    tmp_path: Path,
) -> None:
    model = _trained_model()
    metadata = save_isolation_forest_artifact(model, tmp_path)
    data = _read_metadata_file(tmp_path)
    model_digest = hashlib.sha256(
        (tmp_path / MODEL_FILENAME).read_bytes()
    ).hexdigest()

    assert set(data) == {
        "schema_version",
        "model_type",
        "scikit_learn_version",
        "python_version",
        "feature_names",
        "config",
        "training_row_count",
        "model_file",
        "model_sha256",
    }
    assert data["schema_version"] == ARTIFACT_SCHEMA_VERSION
    assert data["model_type"] == "IsolationForest"
    assert data["model_file"] == MODEL_FILENAME
    assert data["feature_names"] == list(APPROVED_FEATURE_COLUMNS)
    assert data["config"] == {
        "n_estimators": 20,
        "max_samples": "auto",
        "contamination": "auto",
        "random_state": 42,
    }
    assert data["training_row_count"] == 80
    assert data["model_sha256"] == model_digest == metadata.model_sha256
    serialized = json.dumps(data)
    assert "is_anomaly" not in serialized
    assert "anomaly_type" not in serialized


def test_metadata_reader_returns_validated_metadata(tmp_path: Path) -> None:
    model = _trained_model()
    saved_metadata = save_isolation_forest_artifact(model, tmp_path)

    loaded_metadata = load_model_artifact_metadata(tmp_path)

    assert loaded_metadata == saved_metadata
    assert isinstance(loaded_metadata, ModelArtifactMetadata)


@pytest.mark.parametrize(
    ("n_estimators", "max_samples", "contamination", "random_state"),
    [
        (12, 24, 0.1, 7),
        (15, 0.5, "auto", 11),
        (10, "auto", 0.2, 3),
    ],
)
def test_artifact_roundtrip_preserves_config_variants(
    tmp_path: Path,
    n_estimators: int,
    max_samples: int | float | str,
    contamination: float | str,
    random_state: int,
) -> None:
    model = _trained_model(
        IsolationForestConfig(
            n_estimators=n_estimators,
            max_samples=max_samples,  # type: ignore[arg-type]
            contamination=contamination,  # type: ignore[arg-type]
            random_state=random_state,
        )
    )
    save_isolation_forest_artifact(model, tmp_path)

    loaded = load_isolation_forest_artifact(tmp_path)

    assert loaded.config == model.config
    assert loaded.training_row_count == 80


def test_save_requires_trained_isolation_forest(tmp_path: Path) -> None:
    with pytest.raises(TypeError, match="TrainedIsolationForest"):
        save_isolation_forest_artifact(object(), tmp_path)  # type: ignore[arg-type]


def test_save_rejects_target_path_that_is_a_file(tmp_path: Path) -> None:
    target = tmp_path / "not-a-directory"
    target.write_text("file", encoding="utf-8")

    with pytest.raises(ModelArtifactError, match="not a directory"):
        save_isolation_forest_artifact(_trained_model(), target)


def test_save_rejects_empty_artifact_directory() -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        save_isolation_forest_artifact(_trained_model(), "   ")


def test_save_rejects_non_path_like_artifact_directory() -> None:
    with pytest.raises(TypeError, match="path-like"):
        save_isolation_forest_artifact(
            _trained_model(), 123  # type: ignore[arg-type]
        )


def test_load_model_artifact_metadata_missing_directory(tmp_path: Path) -> None:
    with pytest.raises(ModelArtifactError, match="does not exist"):
        load_model_artifact_metadata(tmp_path / "missing")


def test_load_missing_artifact_files(tmp_path: Path) -> None:
    with pytest.raises(ModelArtifactError, match="metadata file was not found"):
        load_isolation_forest_artifact(tmp_path)

    model = _trained_model()
    save_isolation_forest_artifact(model, tmp_path)
    (tmp_path / MODEL_FILENAME).unlink()
    with pytest.raises(ModelArtifactError, match="model artifact file was not found"):
        load_isolation_forest_artifact(tmp_path)

    (tmp_path / METADATA_FILENAME).unlink()
    with pytest.raises(ModelArtifactError, match="metadata file was not found"):
        load_isolation_forest_artifact(tmp_path)

    with pytest.raises(ModelArtifactError, match="does not exist"):
        load_isolation_forest_artifact(tmp_path / "missing")


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda data: data.pop("config"), "missing required fields"),
        (lambda data: data.update({"unexpected": 1}), "unexpected fields"),
        (lambda data: data.update({"schema_version": 99}), "schema version"),
        (lambda data: data.update({"model_type": "Other"}), "model_type"),
        (
            lambda data: data.update({"feature_names": ["response_time_ms"]}),
            "feature_names",
        ),
        (
            lambda data: data.update({"training_row_count": 0}),
            "training_row_count",
        ),
        (
            lambda data: data.update({"model_file": "../model.joblib"}),
            "model_file",
        ),
        (lambda data: data.update({"model_sha256": "abc"}), "model_sha256"),
        (
            lambda data: data["config"].update({"n_estimators": 0}),  # type: ignore[union-attr]
            "n_estimators",
        ),
        (
            lambda data: data["config"].pop("random_state"),  # type: ignore[union-attr]
            "random_state",
        ),
    ],
)
def test_load_rejects_invalid_metadata_content(
    tmp_path: Path,
    mutate: object,
    message: str,
) -> None:
    model = _trained_model()
    save_isolation_forest_artifact(model, tmp_path)
    data = _read_metadata_file(tmp_path)
    assert callable(mutate)
    mutate(data)  # type: ignore[operator]
    _write_metadata_file(tmp_path, data)

    with pytest.raises(ModelArtifactError, match=message):
        load_isolation_forest_artifact(tmp_path)


def test_load_rejects_malformed_metadata_json(tmp_path: Path) -> None:
    model = _trained_model()
    save_isolation_forest_artifact(model, tmp_path)
    _metadata_path(tmp_path).write_text("{not valid json", encoding="utf-8")

    with pytest.raises(ModelArtifactError, match="could not be read"):
        load_isolation_forest_artifact(tmp_path)


def test_load_rejects_metadata_that_is_not_a_json_object(tmp_path: Path) -> None:
    model = _trained_model()
    save_isolation_forest_artifact(model, tmp_path)
    _metadata_path(tmp_path).write_text("[]", encoding="utf-8")

    with pytest.raises(ModelArtifactError, match="JSON object"):
        load_isolation_forest_artifact(tmp_path)


def test_load_rejects_metadata_with_non_object_config(tmp_path: Path) -> None:
    model = _trained_model()
    save_isolation_forest_artifact(model, tmp_path)
    data = _read_metadata_file(tmp_path)
    data["config"] = "not-an-object"
    _write_metadata_file(tmp_path, data)

    with pytest.raises(ModelArtifactError, match="config must be a JSON object"):
        load_isolation_forest_artifact(tmp_path)


def test_load_rejects_metadata_with_non_list_feature_names(tmp_path: Path) -> None:
    model = _trained_model()
    save_isolation_forest_artifact(model, tmp_path)
    data = _read_metadata_file(tmp_path)
    data["feature_names"] = list(APPROVED_FEATURE_COLUMNS)[0]
    _write_metadata_file(tmp_path, data)

    with pytest.raises(ModelArtifactError, match="feature_names must be a list"):
        load_isolation_forest_artifact(tmp_path)


def test_load_rejects_tampered_model_file_checksum(tmp_path: Path) -> None:
    model = _trained_model()
    save_isolation_forest_artifact(model, tmp_path)
    model_path = tmp_path / MODEL_FILENAME
    model_path.write_bytes(model_path.read_bytes() + b"tampered")

    with pytest.raises(ModelArtifactError, match="checksum does not match"):
        load_isolation_forest_artifact(tmp_path)


def test_load_rejects_metadata_config_mismatch(tmp_path: Path) -> None:
    model = _trained_model()
    save_isolation_forest_artifact(model, tmp_path)
    data = _read_metadata_file(tmp_path)
    data["config"]["random_state"] = 99  # type: ignore[index]
    _write_metadata_file(tmp_path, data)

    with pytest.raises(ModelArtifactError, match="random_state"):
        load_isolation_forest_artifact(tmp_path)


def test_load_rejects_non_isolation_forest_object(tmp_path: Path) -> None:
    model = _trained_model()
    save_isolation_forest_artifact(model, tmp_path)
    joblib.dump({"not": "a model"}, tmp_path / MODEL_FILENAME)
    data = _read_metadata_file(tmp_path)
    _update_model_checksum(tmp_path, data)
    _write_metadata_file(tmp_path, data)

    with pytest.raises(ModelArtifactError, match="IsolationForest"):
        load_isolation_forest_artifact(tmp_path)


def test_load_rejects_estimator_with_wrong_feature_count(tmp_path: Path) -> None:
    model = _trained_model()
    save_isolation_forest_artifact(model, tmp_path)
    wrong_width_estimator = IsolationForest(
        n_estimators=20,
        max_samples="auto",
        contamination="auto",
        random_state=42,
        n_jobs=1,
    )
    wrong_width_estimator.fit(
        tuple(row[:4] for row in _matrix(40).rows)
    )
    joblib.dump(wrong_width_estimator, tmp_path / MODEL_FILENAME)
    data = _read_metadata_file(tmp_path)
    _update_model_checksum(tmp_path, data)
    _write_metadata_file(tmp_path, data)

    with pytest.raises(ModelArtifactError, match="feature count"):
        load_isolation_forest_artifact(tmp_path)


def test_load_rejects_corrupt_model_file_with_matching_checksum(
    tmp_path: Path,
) -> None:
    model = _trained_model()
    save_isolation_forest_artifact(model, tmp_path)
    (tmp_path / MODEL_FILENAME).write_bytes(b"not a joblib artifact")
    data = _read_metadata_file(tmp_path)
    _update_model_checksum(tmp_path, data)
    _write_metadata_file(tmp_path, data)

    with pytest.raises(ModelArtifactError, match="could not be loaded"):
        load_isolation_forest_artifact(tmp_path)


def test_load_rejects_unfitted_estimator(tmp_path: Path) -> None:
    model = _trained_model()
    save_isolation_forest_artifact(model, tmp_path)
    unfitted_estimator = IsolationForest(
        n_estimators=20,
        max_samples="auto",
        contamination="auto",
        random_state=42,
        n_jobs=1,
    )
    unfitted_estimator.n_features_in_ = len(APPROVED_FEATURE_COLUMNS)
    joblib.dump(unfitted_estimator, tmp_path / MODEL_FILENAME)
    data = _read_metadata_file(tmp_path)
    _update_model_checksum(tmp_path, data)
    _write_metadata_file(tmp_path, data)

    with pytest.raises(ModelArtifactError, match="loaded model artifact is invalid"):
        load_isolation_forest_artifact(tmp_path)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("schema_version", 2, "schema_version"),
        ("model_type", "Other", "model_type"),
        ("scikit_learn_version", "", "scikit_learn_version"),
        ("python_version", " ", "python_version"),
        ("feature_names", ("response_time_ms",), "feature_names"),
        ("config", {"n_estimators": 20}, "config"),
        ("training_row_count", True, "training_row_count"),
        ("model_file", "other.joblib", "model_file"),
        ("model_sha256", "A" * 64, "model_sha256"),
    ],
)
def test_metadata_dataclass_rejects_invalid_values(
    field: str,
    value: object,
    message: str,
) -> None:
    valid = ModelArtifactMetadata(
        schema_version=ARTIFACT_SCHEMA_VERSION,
        model_type="IsolationForest",
        scikit_learn_version="1.10.0",
        python_version="3.14.11",
        feature_names=APPROVED_FEATURE_COLUMNS,
        config=IsolationForestConfig(),
        training_row_count=10,
        model_file=MODEL_FILENAME,
        model_sha256="a" * 64,
    )

    with pytest.raises((TypeError, ValueError), match=message):
        replace(valid, **{field: value})


def test_artifact_roundtrip_does_not_require_or_embed_evaluation_labels(
    tmp_path: Path,
) -> None:
    events, labels = generate_dataset(
        n_events=90, anomaly_rate=0.2, seed=17
    )
    plain_matrix = prepare_feature_matrix(events)
    labelled_matrix = prepare_feature_matrix(
        {
            **event.to_row(),
            "is_anomaly": label.is_anomaly,
            "anomaly_type": label.anomaly_type,
        }
        for event, label in zip(events, labels)
    )
    plain_train, plain_eval = split_feature_matrix(plain_matrix)
    labelled_train, labelled_eval = split_feature_matrix(labelled_matrix)
    config = IsolationForestConfig(n_estimators=12, random_state=5)
    plain_model = train_isolation_forest(plain_train, config)
    labelled_model = train_isolation_forest(labelled_train, config)

    plain_dir = tmp_path / "plain"
    labelled_dir = tmp_path / "labelled"
    save_isolation_forest_artifact(plain_model, plain_dir)
    save_isolation_forest_artifact(labelled_model, labelled_dir)

    plain_loaded = load_isolation_forest_artifact(plain_dir)
    labelled_loaded = load_isolation_forest_artifact(labelled_dir)
    assert (
        predict_isolation_forest(plain_loaded, plain_eval)
        == predict_isolation_forest(labelled_loaded, labelled_eval)
    )
    metadata_text = _metadata_path(plain_dir).read_text(encoding="utf-8")
    assert "is_anomaly" not in metadata_text
    assert "anomaly_type" not in metadata_text
