"""Tests for the read-only evaluation-label explorer and label filters."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.dashboard.queries import (
    Pagination,
    build_label_filters,
    query_evaluation_labels,
)
from src.dashboard.ui import evaluation_label_row
from src.data.generate import GroundTruthLabel, TelemetryEvent
from src.data.storage import TelemetryDatabase

TELEMETRY_ROW_COLUMNS = [
    "event_id",
    "timestamp",
    "response_time_ms",
    "error_count",
    "request_volume",
    "cpu_utilization_pct",
    "memory_utilization_pct",
]
LABEL_ROW_COLUMNS = ["event_id", "is_anomaly", "anomaly_type"]


def _make_database(tmp_path: Path) -> tuple[TelemetryDatabase, list[GroundTruthLabel]]:
    database = TelemetryDatabase(tmp_path / "labels-ui.db")
    events: list[TelemetryEvent] = []
    labels: list[GroundTruthLabel] = []
    for index in range(1, 61):
        event = TelemetryEvent(
            event_id=f"EVT-{index:06d}",
            timestamp=f"2026-01-01T{index // 60:02d}:{index % 60:02d}:00Z",
            response_time_ms=100.0 + index,
            error_count=index % 2,
            request_volume=100 + index,
            cpu_utilization_pct=20.0,
            memory_utilization_pct=30.0,
        )
        events.append(event)
        if index % 3 == 0:
            anomaly_type = (
                "latency_spike" if index % 2 == 0 else "error_burst"
            )
            labels.append(
                GroundTruthLabel(event.event_id, 1, anomaly_type)
            )
        else:
            labels.append(GroundTruthLabel(event.event_id, 0, "none"))
    database.insert_events(events)
    database.insert_labels(labels)
    return database, labels


def _run_ui(db_path: Path) -> AppTest:
    script = (
        "from src.dashboard.ui import render_dashboard\n"
        f"render_dashboard(db_path={str(db_path)!r})\n"
    )
    return AppTest.from_string(script, default_timeout=15).run()


def _frame_for_columns(at: AppTest, columns: list[str]):
    return next(
        frame.value
        for frame in at.dataframe
        if list(frame.value.columns) == columns
    )


def test_evaluation_label_row_outputs_label_fields_only() -> None:
    label = GroundTruthLabel("EVT-000001", 1, "latency_spike")
    row = evaluation_label_row(label)

    assert row == {
        "event_id": "EVT-000001",
        "is_anomaly": 1,
        "anomaly_type": "latency_spike",
    }
    assert list(row) == LABEL_ROW_COLUMNS


def test_label_explorer_filters_paginates_and_stays_separate(
    tmp_path: Path,
) -> None:
    database, labels = _make_database(tmp_path)
    at = _run_ui(database.db_path)
    assert not at.exception

    telemetry_frame = _frame_for_columns(at, TELEMETRY_ROW_COLUMNS)
    label_frame = _frame_for_columns(at, LABEL_ROW_COLUMNS)
    assert len(telemetry_frame) == 50
    assert "is_anomaly" not in telemetry_frame.columns
    assert "anomaly_type" not in telemetry_frame.columns
    assert len(label_frame) == 50
    assert list(label_frame["event_id"]) == [
        label.event_id for label in labels[:50]
    ]
    captions = [caption.value for caption in at.caption]
    assert (
        "Showing 1-50 of 60 evaluation labels (page 1 of 2)." in captions
    )
    assert any(
        "Evaluation labels are stored separately from telemetry" in caption
        for caption in captions
    )

    page_select = next(
        selectbox
        for selectbox in at.selectbox
        if selectbox.key == "label_page"
    )
    at = page_select.select(2).run()
    assert not at.exception
    label_frame = _frame_for_columns(at, LABEL_ROW_COLUMNS)
    assert len(label_frame) == 10
    assert list(label_frame["event_id"]) == [
        label.event_id for label in labels[50:]
    ]
    assert any(
        caption.value
        == "Showing 51-60 of 60 evaluation labels (page 2 of 2)."
        for caption in at.caption
    )

    # Filters apply to the label table only, not the telemetry table.
    status_select = next(
        selectbox
        for selectbox in at.selectbox
        if selectbox.key == "label_filter_status"
    )
    at = status_select.select("Anomalies only").run()
    assert not at.exception
    anomalies = [label for label in labels if label.is_anomaly == 1]
    label_frame = _frame_for_columns(at, LABEL_ROW_COLUMNS)
    assert len(label_frame) == len(anomalies)
    assert all(label_frame["is_anomaly"] == 1)
    assert any(
        caption.value
        == "Showing 1-20 of 20 evaluation labels (page 1 of 1)."
        for caption in at.caption
    )
    telemetry_frame = _frame_for_columns(at, TELEMETRY_ROW_COLUMNS)
    assert len(telemetry_frame) == 50

    anomaly_type_input = next(
        text_input
        for text_input in at.text_input
        if text_input.key == "label_filter_anomaly_type"
    )
    at = anomaly_type_input.input("latency_spike").run()
    assert not at.exception
    latency_labels = [
        label for label in labels if label.anomaly_type == "latency_spike"
    ]
    label_frame = _frame_for_columns(at, LABEL_ROW_COLUMNS)
    assert len(label_frame) == len(latency_labels) == 10
    assert all(label_frame["anomaly_type"] == "latency_spike")

    label_event_input = next(
        text_input
        for text_input in at.text_input
        if text_input.key == "label_filter_event_id"
    )
    target_id = latency_labels[0].event_id
    at = label_event_input.input(target_id).run()
    assert not at.exception
    label_frame = _frame_for_columns(at, LABEL_ROW_COLUMNS)
    assert list(label_frame["event_id"]) == [target_id]

    at = anomaly_type_input.input("no-such-type").run()
    assert not at.exception
    assert any(
        info.value == "No evaluation labels match the current filters."
        for info in at.info
    )
    assert not any(
        list(frame.value.columns) == LABEL_ROW_COLUMNS
        for frame in at.dataframe
    )
    assert any(
        list(frame.value.columns) == TELEMETRY_ROW_COLUMNS
        for frame in at.dataframe
    )


def test_label_explorer_page_size_and_other_filters(
    tmp_path: Path,
) -> None:
    database, labels = _make_database(tmp_path)
    at = _run_ui(database.db_path)
    assert not at.exception

    error_burst_input = next(
        text_input
        for text_input in at.text_input
        if text_input.key == "label_filter_anomaly_type"
    )
    at = error_burst_input.input("error_burst").run()
    assert not at.exception
    error_burst_labels = [
        label for label in labels if label.anomaly_type == "error_burst"
    ]
    label_frame = _frame_for_columns(at, LABEL_ROW_COLUMNS)
    assert len(label_frame) == len(error_burst_labels) == 10

    # Clear the anomaly-type filter and test page size directly.
    error_burst_input = next(
        text_input
        for text_input in at.text_input
        if text_input.key == "label_filter_anomaly_type"
    )
    at = error_burst_input.input("").run()
    assert not at.exception
    page_size_select = next(
        selectbox
        for selectbox in at.selectbox
        if selectbox.key == "label_page_size"
    )
    at = page_size_select.select(10).run()
    assert not at.exception
    label_frame = _frame_for_columns(at, LABEL_ROW_COLUMNS)
    assert len(label_frame) == 10
    assert list(label_frame["event_id"]) == [
        label.event_id for label in labels[:10]
    ]
    assert any(
        caption.value
        == "Showing 1-10 of 60 evaluation labels (page 1 of 6)."
        for caption in at.caption
    )

    page_select = next(
        selectbox
        for selectbox in at.selectbox
        if selectbox.key == "label_page"
    )
    at = page_select.select(3).run()
    assert not at.exception
    label_frame = _frame_for_columns(at, LABEL_ROW_COLUMNS)
    assert list(label_frame["event_id"]) == [
        label.event_id for label in labels[20:30]
    ]
    assert any(
        caption.value
        == "Showing 21-30 of 60 evaluation labels (page 3 of 6)."
        for caption in at.caption
    )


def test_label_explorer_normal_filter_and_empty_state(
    tmp_path: Path,
) -> None:
    database, labels = _make_database(tmp_path)
    at = _run_ui(database.db_path)
    assert not at.exception

    status_select = next(
        selectbox
        for selectbox in at.selectbox
        if selectbox.key == "label_filter_status"
    )
    at = status_select.select("Normal only").run()
    assert not at.exception
    normal_labels = [label for label in labels if label.is_anomaly == 0]
    label_frame = _frame_for_columns(at, LABEL_ROW_COLUMNS)
    assert len(label_frame) == len(normal_labels) == 40
    assert all(label_frame["is_anomaly"] == 0)
    assert all(label_frame["anomaly_type"] == "none")

    empty_path = tmp_path / "no-labels.db"
    empty = TelemetryDatabase(empty_path)
    empty.insert_events(
        [
            TelemetryEvent(
                "EVT-ONLY",
                "2026-01-01T00:00:00Z",
                100.0,
                0,
                10,
                20.0,
                30.0,
            )
        ]
    )
    empty_at = _run_ui(empty_path)
    assert not empty_at.exception
    assert any(
        info.value == "No evaluation labels match the current filters."
        for info in empty_at.info
    )
    assert not any(
        list(frame.value.columns) == LABEL_ROW_COLUMNS
        for frame in empty_at.dataframe
    )


def test_query_evaluation_labels_filter_helper_remains_read_only(
    tmp_path: Path,
) -> None:
    database, labels = _make_database(tmp_path)
    filters = build_label_filters(
        event_id_contains="EVT-",
        is_anomaly=True,
        anomaly_type="latency_spike",
    )

    page = query_evaluation_labels(
        database,
        Pagination(page=2, page_size=5),
        filters=filters,
    )
    expected = [
        label
        for label in labels
        if label.is_anomaly == 1 and label.anomaly_type == "latency_spike"
    ]
    assert page.total == len(expected) == 10
    assert [label.event_id for label in page.items] == [
        label.event_id for label in expected[5:10]
    ]
    assert database.fetch_labels() == labels
    assert database.count_events() == 60
