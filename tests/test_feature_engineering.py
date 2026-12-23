"""Tests for the telemetry feature-engineering layer."""

from __future__ import annotations

import copy
from types import SimpleNamespace

import pytest

from src.data.generate import FEATURE_COLUMNS, generate_dataset
from src.features import (
    APPROVED_FEATURE_COLUMNS,
    EXCLUDED_FIELDS,
    FeatureMatrix,
    FeaturePreparationError,
    prepare_feature_matrix,
)


def _record(**overrides: object) -> dict[str, object]:
    """Return one valid mapping-based telemetry record."""
    record: dict[str, object] = {
        "event_id": "EVT-000001",
        "timestamp": "2026-01-01T00:00:00Z",
        "response_time_ms": 165.68,
        "error_count": 0,
        "request_volume": 446,
        "cpu_utilization_pct": 49.57,
        "memory_utilization_pct": 50.8,
    }
    record.update(overrides)
    return record


def test_approved_features_match_canonical_feature_columns() -> None:
    assert APPROVED_FEATURE_COLUMNS == FEATURE_COLUMNS
    assert set(APPROVED_FEATURE_COLUMNS).isdisjoint(
        {"event_id", "timestamp", "is_anomaly", "anomaly_type"}
    )
    assert set(EXCLUDED_FIELDS) == {
        "event_id",
        "timestamp",
        "is_anomaly",
        "anomaly_type",
    }


def test_prepare_feature_matrix_selects_features_in_fixed_order() -> None:
    records = [
        {
            "memory_utilization_pct": 50.8,
            "event_id": "EVT-000001",
            "request_volume": 446,
            "response_time_ms": 165.68,
            "cpu_utilization_pct": 49.57,
            "error_count": 0,
            "timestamp": "2026-01-01T00:00:00Z",
        },
        _record(
            event_id="EVT-000002",
            response_time_ms=900.5,
            error_count=3,
            request_volume=700,
            cpu_utilization_pct=80.0,
            memory_utilization_pct=85.0,
        ),
    ]

    matrix = prepare_feature_matrix(records)

    assert matrix == FeatureMatrix(
        feature_names=APPROVED_FEATURE_COLUMNS,
        rows=(
            (165.68, 0.0, 446.0, 49.57, 50.8),
            (900.5, 3.0, 700.0, 80.0, 85.0),
        ),
        event_ids=("EVT-000001", "EVT-000002"),
    )
    assert matrix.row_count == 2
    assert matrix.feature_count == 5


def test_evaluation_label_fields_are_never_in_features() -> None:
    normal = _record(event_id="EVT-1", is_anomaly=0, anomaly_type="none")
    anomalous = _record(
        event_id="EVT-1", is_anomaly=1, anomaly_type="latency_spike"
    )

    normal_matrix = prepare_feature_matrix([normal])
    anomalous_matrix = prepare_feature_matrix([anomalous])

    assert set(normal_matrix.feature_names).isdisjoint(
        {"is_anomaly", "anomaly_type"}
    )
    assert normal_matrix == anomalous_matrix


def test_event_id_mapping_preserves_input_order_separately() -> None:
    records = [
        _record(event_id="EVT-B", response_time_ms=200.0),
        _record(event_id="EVT-A", response_time_ms=100.0),
    ]

    matrix = prepare_feature_matrix(records)

    assert matrix.event_ids == ("EVT-B", "EVT-A")
    assert matrix.rows[0][0] == 200.0
    assert matrix.rows[1][0] == 100.0
    assert "EVT-B" not in matrix.feature_names
    assert "EVT-A" not in matrix.feature_names


def test_prepare_feature_matrix_accepts_generated_telemetry_events() -> None:
    events, _ = generate_dataset(n_events=25, anomaly_rate=0.2, seed=7)

    matrix = prepare_feature_matrix(events)

    assert matrix.row_count == len(events)
    assert matrix.feature_count == len(APPROVED_FEATURE_COLUMNS)
    assert matrix.event_ids == tuple(event.event_id for event in events)
    assert matrix.rows == tuple(
        (
            float(event.response_time_ms),
            float(event.error_count),
            float(event.request_volume),
            float(event.cpu_utilization_pct),
            float(event.memory_utilization_pct),
        )
        for event in events
    )


def test_empty_input_returns_empty_matrix() -> None:
    empty_list_matrix = prepare_feature_matrix([])
    empty_iterator_matrix = prepare_feature_matrix(iter(()))

    assert empty_list_matrix == empty_iterator_matrix
    assert empty_list_matrix.feature_names == APPROVED_FEATURE_COLUMNS
    assert empty_list_matrix.rows == ()
    assert empty_list_matrix.event_ids == ()
    assert empty_list_matrix.row_count == 0
    assert empty_list_matrix.feature_count == 5


def test_missing_features_are_reported() -> None:
    record = _record(event_id="EVT-MISSING")
    del record["memory_utilization_pct"]

    with pytest.raises(FeaturePreparationError) as exc_info:
        prepare_feature_matrix([record])

    error = exc_info.value
    assert len(error.issues) == 1
    issue = error.issues[0]
    assert issue.record_index == 0
    assert issue.event_id == "EVT-MISSING"
    assert issue.field == "memory_utilization_pct"
    assert issue.message == "memory_utilization_pct is missing"
    assert "record 1 (event EVT-MISSING)" in str(error)
    assert "memory_utilization_pct" in str(error)


def test_missing_attribute_on_attribute_based_record_is_reported() -> None:
    record = SimpleNamespace(
        event_id="EVT-NOATTR",
        response_time_ms=100.0,
        error_count=0,
        request_volume=100,
        cpu_utilization_pct=20.0,
    )

    with pytest.raises(FeaturePreparationError) as exc_info:
        prepare_feature_matrix([record])

    issue = exc_info.value.issues[0]
    assert issue.event_id == "EVT-NOATTR"
    assert issue.field == "memory_utilization_pct"
    assert issue.message == "memory_utilization_pct is missing"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("response_time_ms", "fast", "must be a number"),
        ("error_count", "1", "must be an integer"),
        ("error_count", 1.5, "must be an integer"),
        ("request_volume", True, "must be an integer"),
        ("cpu_utilization_pct", None, "must be a number"),
        ("memory_utilization_pct", False, "must be a number"),
    ],
)
def test_non_numeric_values_are_rejected(
    field: str, value: object, message: str
) -> None:
    with pytest.raises(FeaturePreparationError) as exc_info:
        prepare_feature_matrix([_record(**{field: value})])

    issue = exc_info.value.issues[0]
    assert issue.field == field
    assert message in issue.message


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("response_time_ms", float("nan")),
        ("response_time_ms", float("inf")),
        ("response_time_ms", float("-inf")),
        ("cpu_utilization_pct", float("nan")),
        ("memory_utilization_pct", float("inf")),
    ],
)
def test_nan_and_infinite_values_are_rejected(
    field: str, value: float
) -> None:
    with pytest.raises(FeaturePreparationError) as exc_info:
        prepare_feature_matrix([_record(**{field: value})])

    issue = exc_info.value.issues[0]
    assert issue.field == field
    assert issue.message == f"{field} must be finite"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("response_time_ms", 0, "greater than 0"),
        ("response_time_ms", -5.0, "greater than 0"),
        ("error_count", -1, "at least 0"),
        ("request_volume", -10, "at least 0"),
        ("cpu_utilization_pct", -0.1, "between 0 and 100"),
        ("cpu_utilization_pct", 100.1, "between 0 and 100"),
        ("memory_utilization_pct", -1.0, "between 0 and 100"),
        ("memory_utilization_pct", 101.0, "between 0 and 100"),
    ],
)
def test_invalid_domain_values_are_rejected(
    field: str, value: object, message: str
) -> None:
    with pytest.raises(FeaturePreparationError) as exc_info:
        prepare_feature_matrix([_record(**{field: value})])

    issue = exc_info.value.issues[0]
    assert issue.field == field
    assert message in issue.message


@pytest.mark.parametrize("event_id", [None, "", "   ", 123])
def test_invalid_event_ids_are_rejected(event_id: object) -> None:
    with pytest.raises(FeaturePreparationError) as exc_info:
        prepare_feature_matrix([_record(event_id=event_id)])

    issue = exc_info.value.issues[0]
    assert issue.field == "event_id"
    assert issue.event_id is None
    assert "event_id" in issue.message


def test_duplicate_event_ids_are_rejected() -> None:
    records = [
        _record(event_id="EVT-DUP"),
        _record(event_id="EVT-DUP"),
    ]

    with pytest.raises(FeaturePreparationError) as exc_info:
        prepare_feature_matrix(records)

    issue = exc_info.value.issues[0]
    assert issue.record_index == 1
    assert issue.event_id == "EVT-DUP"
    assert issue.field == "event_id"
    assert "duplicate event_id" in issue.message
    assert "record 1" in issue.message


def test_all_invalid_records_are_reported_together() -> None:
    records = [
        _record(event_id="EVT-1", response_time_ms="fast"),
        _record(event_id="EVT-2", error_count=float("nan")),
    ]

    with pytest.raises(FeaturePreparationError) as exc_info:
        prepare_feature_matrix(records)

    issues = exc_info.value.issues
    assert len(issues) == 2
    assert [(issue.record_index, issue.event_id) for issue in issues] == [
        (0, "EVT-1"),
        (1, "EVT-2"),
    ]
    message = str(exc_info.value)
    assert "record 1 (event EVT-1)" in message
    assert "record 2 (event EVT-2)" in message


def test_input_records_are_not_modified() -> None:
    records = [
        _record(event_id="EVT-1"),
        _record(
            event_id="EVT-2",
            response_time_ms=350,
            error_count=2,
            request_volume=600,
            cpu_utilization_pct=70.5,
            memory_utilization_pct=80.5,
        ),
    ]
    original_records = copy.deepcopy(records)
    original_objects = list(records)

    matrix = prepare_feature_matrix(records)

    assert records == original_records
    assert records[0] is original_objects[0]
    assert records[1] is original_objects[1]
    assert matrix.rows[0] == (165.68, 0.0, 446.0, 49.57, 50.8)


def test_feature_preparation_is_reproducible_and_key_order_independent() -> None:
    first = {
        "event_id": "EVT-1",
        "response_time_ms": 165.68,
        "error_count": 0,
        "request_volume": 446,
        "cpu_utilization_pct": 49.57,
        "memory_utilization_pct": 50.8,
    }
    second = {
        "memory_utilization_pct": 50.8,
        "cpu_utilization_pct": 49.57,
        "request_volume": 446,
        "error_count": 0,
        "response_time_ms": 165.68,
        "event_id": "EVT-1",
    }

    first_matrix = prepare_feature_matrix([first])
    second_matrix = prepare_feature_matrix([second])
    repeated_matrix = prepare_feature_matrix([first])

    assert first_matrix == second_matrix == repeated_matrix
    assert first_matrix.feature_names == APPROVED_FEATURE_COLUMNS


@pytest.mark.parametrize(
    ("feature_index", "value", "message"),
    [
        (0, 0.0, "greater than 0"),
        (0, -1.0, "greater than 0"),
        (1, -1.0, "non-negative integer"),
        (1, 1.5, "non-negative integer"),
        (2, -2.0, "non-negative integer"),
        (3, -0.1, "between 0 and 100"),
        (3, 100.1, "between 0 and 100"),
        (4, -1.0, "between 0 and 100"),
        (4, 101.0, "between 0 and 100"),
    ],
)
def test_feature_matrix_rejects_domain_invalid_rows(
    feature_index: int, value: float, message: str
) -> None:
    row = [165.68, 0.0, 446.0, 49.57, 50.8]
    row[feature_index] = value

    with pytest.raises(ValueError) as exc_info:
        FeatureMatrix(
            feature_names=APPROVED_FEATURE_COLUMNS,
            rows=(tuple(row),),
            event_ids=("EVT-1",),
        )

    assert message in str(exc_info.value)


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (True, "must be a number"),
        ("165.68", "must be a number"),
        (float("nan"), "must be finite"),
        (float("inf"), "must be finite"),
    ],
)
def test_feature_matrix_rejects_non_numeric_or_non_finite_values(
    value: object, message: str
) -> None:
    with pytest.raises(ValueError) as exc_info:
        FeatureMatrix(
            feature_names=APPROVED_FEATURE_COLUMNS,
            rows=((value, 0.0, 446.0, 49.57, 50.8),),
            event_ids=("EVT-1",),
        )

    assert message in str(exc_info.value)


@pytest.mark.parametrize("event_id", ["", "   ", 123, None])
def test_feature_matrix_rejects_invalid_event_ids(event_id: object) -> None:
    with pytest.raises(ValueError) as exc_info:
        FeatureMatrix(
            feature_names=APPROVED_FEATURE_COLUMNS,
            rows=((165.68, 0.0, 446.0, 49.57, 50.8),),
            event_ids=(event_id,),
        )

    assert "non-empty string" in str(exc_info.value)


def test_feature_matrix_rejects_duplicate_event_ids() -> None:
    with pytest.raises(ValueError) as exc_info:
        FeatureMatrix(
            feature_names=APPROVED_FEATURE_COLUMNS,
            rows=(
                (165.68, 0.0, 446.0, 49.57, 50.8),
                (200.0, 1.0, 500.0, 60.0, 65.0),
            ),
            event_ids=("EVT-DUP", "EVT-DUP"),
        )

    assert "event_ids must be unique" in str(exc_info.value)
