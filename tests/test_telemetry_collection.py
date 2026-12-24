"""Tests for schema migrations and automatic demo telemetry collection."""

from __future__ import annotations

import http.client
import re
import sqlite3
import threading
import time
from dataclasses import FrozenInstanceError, asdict
from pathlib import Path
from urllib.parse import urlencode

import pytest

from src.collection import (
    DEFAULT_BATCH_SIZE,
    MIN_RESPONSE_TIME_MS,
    DemoTelemetryCollector,
    ProcessResourceSampler,
)
from src.collection import __main__ as collection_cli
from src.data.generate import generate_dataset
from src.data.importer import import_csv_dataset
from src.data.migrations import (
    BASELINE_SCHEMA_SQL,
    CURRENT_SCHEMA_VERSION,
    MIGRATIONS,
    run_migrations,
)
from src.data.storage import (
    ALLOWED_HTTP_METHODS,
    TEST_RESULT_STATUSES,
    TEST_RUN_STATUSES,
    CollectedTelemetryEvent,
    InsertSummary,
    TelemetryDatabase,
    TestResult,
    TestRun,
)
from src.demo_app.instrumentation import RequestInstrumentation, RequestObservation
from src.demo_app.server import create_demo_server
from src.demo_app.state import DemoApplication


def _sample_collected(**overrides: object) -> CollectedTelemetryEvent:
    values: dict[str, object] = {
        "event_id": "demo-1",
        "timestamp": "2026-12-24T00:00:00.000Z",
        "endpoint": "login",
        "http_method": "POST",
        "response_status": 200,
        "response_time_ms": 12.5,
        "error_count": 0,
        "request_volume": 1,
        "cpu_utilization_pct": 1.25,
        "memory_utilization_pct": 3.5,
        "test_run_id": None,
    }
    values.update(overrides)
    return CollectedTelemetryEvent(**values)  # type: ignore[arg-type]


def _sample_observation(**overrides: object) -> RequestObservation:
    values: dict[str, object] = {
        "observed_at": "2026-12-24T00:00:00.000Z",
        "route": "login",
        "method": "POST",
        "status_code": 200,
        "duration_ms": 12.5,
    }
    values.update(overrides)
    return RequestObservation(**values)  # type: ignore[arg-type]


def _sample_test_result(**overrides: object) -> TestResult:
    values: dict[str, object] = {
        "run_id": "run-1",
        "test_name": "login_page",
        "status": "passed",
        "started_at": "2026-12-24T00:00:01Z",
        "duration_ms": 10.0,
        "error_message": None,
    }
    values.update(overrides)
    return TestResult(**values)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Additive versioned schema migrations
# ---------------------------------------------------------------------------


def test_new_database_records_ordered_additive_migrations(
    tmp_path: Path,
) -> None:
    database = TelemetryDatabase(tmp_path / "new.db")

    assert CURRENT_SCHEMA_VERSION == 3
    assert [migration.version for migration in MIGRATIONS] == [1, 2, 3]
    assert database.schema_version() == CURRENT_SCHEMA_VERSION
    assert database.current_schema_version == CURRENT_SCHEMA_VERSION
    applied = database.get_applied_migrations()
    assert [row[0] for row in applied] == [1, 2, 3]
    assert applied[0][1] == "baseline_telemetry_schema"
    assert applied[1][1] == "telemetry_request_metadata"
    assert applied[2][1] == "qa_test_runs_and_results"
    assert all(row[2].endswith("Z") for row in applied)

    with sqlite3.connect(database.db_path) as connection:
        telemetry_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(telemetry_events)"
            ).fetchall()
        }
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
    assert {
        "endpoint",
        "http_method",
        "response_status",
        "test_run_id",
    }.issubset(telemetry_columns)
    assert {"schema_migrations", "test_runs", "test_results"}.issubset(tables)


def test_legacy_database_is_migrated_without_losing_historical_data(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "legacy.db"
    events, labels = generate_dataset(n_events=12, anomaly_rate=0.25, seed=7)
    with sqlite3.connect(db_path) as connection:
        connection.executescript(BASELINE_SCHEMA_SQL)
        connection.executemany(
            """
            INSERT INTO telemetry_events (
                event_id, timestamp, response_time_ms, error_count,
                request_volume, cpu_utilization_pct, memory_utilization_pct
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    event.event_id,
                    event.timestamp,
                    event.response_time_ms,
                    event.error_count,
                    event.request_volume,
                    event.cpu_utilization_pct,
                    event.memory_utilization_pct,
                )
                for event in events
            ],
        )
        connection.executemany(
            "INSERT INTO evaluation_labels (event_id, is_anomaly, anomaly_type) "
            "VALUES (?, ?, ?)",
            [
                (label.event_id, label.is_anomaly, label.anomaly_type)
                for label in labels
            ],
        )

    database = TelemetryDatabase(db_path)

    assert database.schema_version() == CURRENT_SCHEMA_VERSION
    assert database.count_events() == 12
    assert database.count_labels() == 12
    assert database.fetch_events() == events
    assert database.fetch_labels() == sorted(
        labels, key=lambda label: label.event_id
    )
    assert database.fetch_collected_events() == []
    assert database.count_collected_events() == 0
    with sqlite3.connect(db_path) as connection:
        legacy_row = connection.execute(
            "SELECT endpoint, http_method, response_status, test_run_id "
            "FROM telemetry_events LIMIT 1"
        ).fetchone()
    assert legacy_row == (None, None, None, None)


def test_migrations_are_idempotent_and_preserve_new_rows(tmp_path: Path) -> None:
    db_path = tmp_path / "idempotent.db"
    database = TelemetryDatabase(db_path)
    database.insert_collected_events([_sample_collected()])
    database.start_test_run("run-1", "suite", started_at="2026-12-24T00:00:00Z")

    reopened = TelemetryDatabase(db_path)
    reopened.initialize()
    with sqlite3.connect(db_path) as connection:
        assert run_migrations(connection) == ()
        migration_count = connection.execute(
            "SELECT COUNT(*) FROM schema_migrations"
        ).fetchone()[0]
        version_count = connection.execute(
            "SELECT COUNT(DISTINCT version) FROM schema_migrations"
        ).fetchone()[0]

    assert migration_count == version_count == CURRENT_SCHEMA_VERSION
    assert reopened.count_events() == 1
    assert reopened.count_collected_events() == 1
    assert reopened.count_test_runs() == 1


def test_migration_adds_missing_columns_when_partial_metadata_exists(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "partial.db"
    with sqlite3.connect(db_path) as connection:
        connection.executescript(BASELINE_SCHEMA_SQL)
        connection.execute("ALTER TABLE telemetry_events ADD COLUMN endpoint TEXT")
    database = TelemetryDatabase(db_path)
    assert database.schema_version() == CURRENT_SCHEMA_VERSION
    with sqlite3.connect(db_path) as connection:
        columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(telemetry_events)"
            ).fetchall()
        }
    assert {"endpoint", "http_method", "response_status", "test_run_id"} <= columns


def test_csv_import_remains_compatible_after_additive_migration(
    tmp_path: Path,
) -> None:
    events, labels = generate_dataset(n_events=8, anomaly_rate=0.25, seed=11)
    from src.data.generate import write_dataset

    write_dataset(events, labels, tmp_path)
    telemetry_path = tmp_path / "telemetry.csv"
    labels_path = tmp_path / "labels.csv"
    db_path = tmp_path / "import.db"
    summary = import_csv_dataset(telemetry_path, labels_path, db_path)

    assert summary.events_inserted.inserted == 8
    assert summary.labels_inserted.inserted == 8
    database = TelemetryDatabase(db_path)
    assert database.schema_version() == CURRENT_SCHEMA_VERSION
    assert database.fetch_events() == events
    assert database.fetch_collected_events() == []
    with sqlite3.connect(db_path) as connection:
        rows = connection.execute(
            "SELECT endpoint, http_method, response_status, test_run_id "
            "FROM telemetry_events"
        ).fetchall()
    assert rows == [(None, None, None, None)] * 8


# ---------------------------------------------------------------------------
# Storage dataclasses and methods
# ---------------------------------------------------------------------------


def test_constants_are_bounded() -> None:
    assert ALLOWED_HTTP_METHODS == {
        "GET",
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
        "OPTIONS",
        "HEAD",
    }
    assert TEST_RUN_STATUSES == {"running", "passed", "failed", "error"}
    assert TEST_RESULT_STATUSES == {"passed", "failed", "skipped"}
    assert MIN_RESPONSE_TIME_MS == 0.001
    assert DEFAULT_BATCH_SIZE == 50


def test_collected_event_validates_and_is_immutable() -> None:
    event = _sample_collected()
    assert event.endpoint == "login"
    with pytest.raises(FrozenInstanceError):
        event.endpoint = "dashboard"  # type: ignore[misc]

    bad_values = [
        {"event_id": ""},
        {"timestamp": "not-a-time"},
        {"timestamp": "2026-12-24T00:00:00"},
        {"endpoint": "Login"},
        {"endpoint": "bad label"},
        {"http_method": "get"},
        {"response_status": 99},
        {"response_status": True},
        {"response_time_ms": 0.0},
        {"response_time_ms": float("nan")},
        {"error_count": -1},
        {"error_count": True},
        {"request_volume": -1},
        {"cpu_utilization_pct": 100.1},
        {"memory_utilization_pct": -0.1},
        {"test_run_id": ""},
    ]
    for overrides in bad_values:
        with pytest.raises((TypeError, ValueError)):
            _sample_collected(**overrides)


@pytest.mark.parametrize(
    "overrides",
    [
        {"event_id": ""},
        {"timestamp": "nope"},
        {"endpoint": "Login"},
        {"http_method": "FETCH"},
        {"response_status": 700},
        {"response_time_ms": -1},
        {"cpu_utilization_pct": 101},
    ],
)
def test_collected_event_constructor_rejects_invalid_overrides(
    overrides: dict[str, object],
) -> None:
    with pytest.raises(ValueError):
        _sample_collected(**overrides)


def test_test_run_and_result_validation() -> None:
    run = TestRun(
        run_id="run-1",
        started_at="2026-12-24T00:00:00Z",
        finished_at="2026-12-24T00:00:05Z",
        suite_name="suite",
        status="passed",
        base_url="http://127.0.0.1:8765",
        test_count=2,
        passed_count=2,
        failed_count=0,
        total_duration_ms=12.0,
        notes="ok",
    )
    assert run.status == "passed"
    for overrides in (
        {"run_id": ""},
        {"started_at": "bad"},
        {"started_at": "2026-12-24T00:00:00"},
        {"finished_at": "bad"},
        {"suite_name": ""},
        {"status": "unknown"},
        {"test_count": -1},
        {"passed_count": -1},
        {"failed_count": -1},
        {"test_count": 1, "passed_count": 1, "failed_count": 1},
        {"total_duration_ms": -1.0},
        {"notes": 5},
    ):
        values = asdict(run)
        values.update(overrides)
        with pytest.raises((TypeError, ValueError)):
            TestRun(**values)  # type: ignore[arg-type]

    result = _sample_test_result()
    assert result.status == "passed"
    for overrides in (
        {"run_id": ""},
        {"test_name": ""},
        {"status": "unknown"},
        {"started_at": "bad"},
        {"duration_ms": -1},
        {"duration_ms": True},
        {"error_message": 5},
    ):
        with pytest.raises((TypeError, ValueError)):
            _sample_test_result(**overrides)


def test_insert_and_fetch_collected_events_with_filters_and_duplicates(
    tmp_path: Path,
) -> None:
    database = TelemetryDatabase(tmp_path / "collected.db")
    first = _sample_collected()
    second = _sample_collected(
        event_id="demo-2",
        timestamp="2026-12-24T00:00:01.000Z",
        endpoint="search",
        http_method="GET",
        response_status=404,
        error_count=1,
        test_run_id="run-1",
    )
    summary = database.insert_collected_events([first, second, first])
    assert summary == InsertSummary(inserted=2, skipped=1)
    assert database.insert_collected_events([]) == InsertSummary(0, 0)
    assert database.count_collected_events() == 2
    assert database.count_collected_events(test_run_id="run-1") == 1
    assert database.fetch_collected_events() == [first, second]
    assert database.fetch_collected_events(endpoint="search") == [second]
    assert database.fetch_collected_events(test_run_id="run-1") == [second]
    assert database.fetch_collected_events(limit=1, offset=1) == [second]
    assert database.fetch_collected_events(test_run_id="missing") == []
    with pytest.raises(TypeError):
        database.insert_collected_events(["not-an-event"])  # type: ignore[list-item]
    with pytest.raises(ValueError):
        database.fetch_collected_events(endpoint="Bad Label")
    with pytest.raises(ValueError):
        database.fetch_collected_events(limit=-1)


def test_start_record_finish_test_run_flow_and_queries(tmp_path: Path) -> None:
    database = TelemetryDatabase(tmp_path / "qa.db")
    started = database.start_test_run(
        " run-1 ",
        "demo-suite",
        started_at="2026-12-24T00:00:00Z",
        base_url="http://127.0.0.1:8765",
        notes=" note ",
    )
    assert started.run_id == "run-1"
    assert started.status == "running"
    assert started.test_count == 0
    assert started.finished_at is None
    assert database.get_test_run("run-1") == started
    assert database.get_test_run("missing") is None
    assert database.count_test_runs() == 1
    assert database.count_test_runs(status="running") == 1

    result_one = _sample_test_result(
        run_id="run-1",
        test_name="a_passed",
        status="passed",
        started_at="2026-12-24T00:00:01Z",
        duration_ms=10.0,
        error_message="ignored",
    )
    result_two = _sample_test_result(
        run_id="run-1",
        test_name="b_failed",
        status="failed",
        started_at="2026-12-24T00:00:02Z",
        duration_ms=15.5,
        error_message="boom",
    )
    result_three = _sample_test_result(
        run_id="run-1",
        test_name="c_skipped",
        status="skipped",
        started_at="2026-12-24T00:00:03Z",
        duration_ms=0.0,
    )
    assert database.record_test_result(result_one) == result_one
    # Replaying an identical result is idempotent and preserves idempotency.
    assert database.record_test_result(result_one) == result_one
    with pytest.raises(ValueError, match="different values"):
        database.record_test_result(
            _sample_test_result(
                run_id="run-1",
                test_name="a_passed",
                status="failed",
                started_at="2026-12-24T00:00:01Z",
                duration_ms=10.0,
            )
        )
    database.record_test_result(result_two)
    database.record_test_result(result_three)
    assert database.count_test_results("run-1") == 3
    assert database.fetch_test_results("run-1") == [
        result_one,
        result_two,
        result_three,
    ]
    assert database.fetch_test_results("run-1", limit=2, offset=1) == [
        result_two,
        result_three,
    ]
    assert database.fetch_test_results("missing") == []

    finished = database.finish_test_run(
        "run-1",
        finished_at="2026-12-24T00:00:04Z",
    )
    assert finished.status == "failed"
    assert finished.finished_at == "2026-12-24T00:00:04Z"
    assert finished.test_count == 3
    assert finished.passed_count == 1
    assert finished.failed_count == 1
    assert finished.total_duration_ms == 25.5
    assert finished.notes == "note"
    assert database.get_test_run("run-1") == finished
    with pytest.raises(ValueError, match="already finished"):
        database.finish_test_run("run-1")
    with pytest.raises(ValueError, match="already finished"):
        database.record_test_result(
            _sample_test_result(run_id="run-1", test_name="late")
        )


def test_test_run_validation_errors_and_defaults(tmp_path: Path) -> None:
    database = TelemetryDatabase(tmp_path / "validation.db")
    with pytest.raises(ValueError, match="run_id"):
        database.start_test_run("", "suite")
    with pytest.raises(ValueError, match="suite_name"):
        database.start_test_run("run", "  ")
    with pytest.raises(ValueError, match="already exists"):
        database.start_test_run("run-1", "suite")
        database.start_test_run("run-1", "suite")
    with pytest.raises(ValueError, match="does not exist"):
        database.record_test_result(
            _sample_test_result(run_id="missing")
        )
    with pytest.raises(TypeError):
        database.record_test_result("not-a-result")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="already exists"):
        database.start_test_run("run-1", "suite", started_at=None)
    with pytest.raises(ValueError, match="status"):
        database.finish_test_run("run-1", status="running")
    with pytest.raises(ValueError, match="does not exist"):
        database.finish_test_run("missing")
    with pytest.raises(ValueError, match="passed test run"):
        database.record_test_result(
            _sample_test_result(
                run_id="run-1", test_name="fail", status="failed"
            )
        )
        database.finish_test_run("run-1", status="passed")
    # The above transaction rolled back the failed result; finish explicitly.
    no_fail_run = database.start_test_run("run-2", "suite")
    assert no_fail_run.base_url is None
    passed = database.finish_test_run("run-2", status="passed")
    assert passed.status == "passed"
    assert passed.test_count == 0
    with pytest.raises(ValueError, match="failed test run"):
        database.finish_test_run(
            database.start_test_run("run-3", "suite").run_id,
            status="failed",
        )
    error_run = database.finish_test_run(
        database.start_test_run("run-4", "suite").run_id,
        status="error",
        notes=" infrastructure ",
    )
    assert error_run.status == "error"
    assert error_run.notes == "infrastructure"
    with pytest.raises(ValueError):
        database.fetch_test_runs(status="unknown")
    with pytest.raises(ValueError):
        database.count_test_runs(status="unknown")


def test_fetch_test_runs_filters_orders_and_paginates(tmp_path: Path) -> None:
    database = TelemetryDatabase(tmp_path / "runs.db")
    database.start_test_run("old", "suite", started_at="2026-12-24T00:00:00Z")
    database.start_test_run("new", "suite", started_at="2026-12-24T00:00:02Z")
    database.finish_test_run("new", finished_at="2026-12-24T00:00:03Z")
    database.start_test_run("mid", "suite", started_at="2026-12-24T00:00:01Z")

    assert [run.run_id for run in database.fetch_test_runs()] == [
        "new",
        "mid",
        "old",
    ]
    assert [run.run_id for run in database.fetch_test_runs(limit=1, offset=1)] == [
        "mid"
    ]
    assert [run.run_id for run in database.fetch_test_runs(status="passed")] == [
        "new"
    ]
    assert database.count_test_runs() == 3
    with pytest.raises(ValueError):
        database.fetch_test_runs(limit=-1)
    with pytest.raises(ValueError):
        database.fetch_test_results("")
    with pytest.raises(ValueError):
        database.count_test_results("")


# ---------------------------------------------------------------------------
# Local process resource sampler
# ---------------------------------------------------------------------------


def test_process_resource_sampler_computes_cpu_delta_memory_and_clamps() -> None:
    walls = iter([10.0, 12.0, 13.0, 14.0])
    cpus = iter([1.0, 1.5, 5.0, 4.0])
    memories = iter([10.0, 200.0, -5.0, None])
    sampler = ProcessResourceSampler(
        monotonic=lambda: next(walls),
        cpu_seconds=lambda: next(cpus),
        memory_pct=lambda: next(memories),
    )
    assert sampler.sample() == (0.0, 10.0)
    # 0.5 CPU seconds over 2 wall seconds = 25%.
    assert sampler.sample() == (25.0, 100.0)
    # Huge spike clamps at 100, negative memory clamps at 0.
    assert sampler.sample() == (100.0, 0.0)
    # Negative CPU delta is not used; None memory becomes 0.
    assert sampler.sample() == (0.0, 0.0)


def test_process_resource_sampler_handles_bad_callbacks_and_invalid_injection() -> None:
    def raises() -> float:
        raise RuntimeError("unavailable")

    sampler = ProcessResourceSampler(
        monotonic=raises,
        cpu_seconds=raises,
        memory_pct=raises,
    )
    assert sampler.sample() == (0.0, 0.0)

    sampler_bool = ProcessResourceSampler(
        monotonic=lambda: True,  # type: ignore[return-value]
        cpu_seconds=lambda: float("nan"),
        memory_pct=lambda: float("inf"),
    )
    assert sampler_bool.sample() == (0.0, 0.0)
    for kwargs in (
        {"monotonic": "bad"},
        {"cpu_seconds": 1},
        {"memory_pct": None},
    ):
        with pytest.raises(TypeError):
            ProcessResourceSampler(**kwargs)  # type: ignore[arg-type]


def test_process_resource_sampler_default_returns_bounded_percentages() -> None:
    sampler = ProcessResourceSampler()
    first = sampler.sample()
    second = sampler.sample()
    for cpu, memory in (first, second):
        assert 0.0 <= cpu <= 100.0
        assert 0.0 <= memory <= 100.0


# ---------------------------------------------------------------------------
# Collector behavior and integration
# ---------------------------------------------------------------------------


def test_collector_validates_constructor_arguments(tmp_path: Path) -> None:
    database = TelemetryDatabase(tmp_path / "collector.db")
    with pytest.raises(TypeError, match="database"):
        DemoTelemetryCollector("not-a-database")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="instrumentation"):
        DemoTelemetryCollector(
            database, instrumentation="bad"  # type: ignore[arg-type]
        )
    with pytest.raises(TypeError, match="sampler"):
        DemoTelemetryCollector(database, sampler=object())  # type: ignore[arg-type]
    for bad_batch in (0, -1, True, 1.5):
        with pytest.raises(ValueError, match="batch_size"):
            DemoTelemetryCollector(database, batch_size=bad_batch)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="event_id_factory"):
        DemoTelemetryCollector(database, event_id_factory="bad")  # type: ignore[arg-type]


def test_collector_buffers_converts_and_auto_flushes_observations(
    tmp_path: Path,
) -> None:
    database = TelemetryDatabase(tmp_path / "collector.db")
    counter = iter(["demo-a", "demo-b"])
    sampler = ProcessResourceSampler(
        monotonic=iter([1.0, 2.0]).__next__,
        cpu_seconds=iter([1.0, 1.5]).__next__,
        memory_pct=lambda: 4.5,
    )
    instrumentation = RequestInstrumentation()
    collector = DemoTelemetryCollector(
        database,
        instrumentation=instrumentation,
        sampler=sampler,
        batch_size=2,
        event_id_factory=lambda observation: next(counter),
    )
    first = _sample_observation(duration_ms=0.0)
    second = _sample_observation(
        route="profile",
        method="POST",
        status_code=400,
        duration_ms=3.25,
    )
    collector.handle_observation(first)
    assert collector.pending_count() == 1
    assert database.count_collected_events() == 0
    collector.handle_observation(second)
    assert collector.pending_count() == 0
    assert collector.flush_count == 1
    rows = database.fetch_collected_events()
    assert [row.event_id for row in rows] == ["demo-a", "demo-b"]
    assert rows[0].timestamp == "2026-12-24T00:00:00.000Z"
    assert rows[0].endpoint == "login"
    assert rows[0].http_method == "POST"
    assert rows[0].response_status == 200
    assert rows[0].response_time_ms == MIN_RESPONSE_TIME_MS
    assert rows[0].error_count == 0
    assert rows[0].request_volume == 1
    assert rows[0].cpu_utilization_pct == 0.0
    assert rows[0].memory_utilization_pct == 4.5
    assert rows[1].response_time_ms == 3.25
    assert rows[1].error_count == 1
    assert rows[1].cpu_utilization_pct == 50.0
    assert rows[1].test_run_id is None
    assert collector.flush() == InsertSummary(0, 0)
    assert collector.close() == InsertSummary(0, 0)
    assert collector.close() == InsertSummary(0, 0)
    assert instrumentation.observations() == ()

    # Subscribers are unsubscribed after close.
    instrumentation.record(
        route="home", method="GET", status_code=200, duration_ms=1.0
    )
    assert collector.pending_count() == 0
    assert database.count_collected_events() == 2
    with pytest.raises(TypeError):
        collector.handle_observation("bad")  # type: ignore[arg-type]


def test_collector_flushes_via_instrumentation_and_isolates_database_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = TelemetryDatabase(tmp_path / "errors.db")
    instrumentation = RequestInstrumentation()
    collector = DemoTelemetryCollector(
        database,
        instrumentation=instrumentation,
        batch_size=1,
    )
    original_insert = database.insert_collected_events
    calls = {"count": 0}

    def failing_insert(events):  # type: ignore[no-untyped-def]
        calls["count"] += 1
        raise sqlite3.OperationalError("temporary failure")

    monkeypatch.setattr(database, "insert_collected_events", failing_insert)
    observation = instrumentation.record(
        route="login", method="GET", status_code=200, duration_ms=1.0
    )
    assert instrumentation.observations() == (observation,)
    assert collector.pending_count() == 1
    assert database.count_collected_events() == 0
    monkeypatch.setattr(database, "insert_collected_events", original_insert)
    summary = collector.flush()
    assert summary == InsertSummary(inserted=1, skipped=0)
    assert calls["count"] == 1
    assert collector.pending_count() == 0

    bad_sampler_called = {"count": 0}

    class BadSampler:
        def sample(self) -> tuple[float, float]:
            bad_sampler_called["count"] += 1
            raise RuntimeError("sampler failed")

    other = DemoTelemetryCollector(
        database,
        sampler=BadSampler(),  # type: ignore[arg-type]
        event_id_factory=lambda observation: "demo-bad-sampler",
    )
    other.handle_observation(_sample_observation(route="home", method="GET"))
    other.flush()
    stored = database.fetch_collected_events()
    bad_row = next(row for row in stored if row.event_id == "demo-bad-sampler")
    assert bad_row.cpu_utilization_pct == 0.0
    assert bad_row.memory_utilization_pct == 0.0
    assert bad_sampler_called["count"] == 1
    other.close()


def test_collector_test_run_association_requires_existing_run_and_restores_context(
    tmp_path: Path,
) -> None:
    database = TelemetryDatabase(tmp_path / "association.db")
    collector = DemoTelemetryCollector(database, batch_size=10)
    assert collector.active_test_run_id is None
    with pytest.raises(ValueError, match="does not exist"):
        collector.set_active_test_run("missing")
    with pytest.raises(ValueError, match="test_run_id"):
        collector.set_active_test_run("  ")

    database.start_test_run("run-1", "suite")
    database.start_test_run("run-2", "suite")
    collector.set_active_test_run("run-1")
    assert collector.active_test_run_id == "run-1"
    with collector.collect_for_test_run("run-2"):
        assert collector.active_test_run_id == "run-2"
        collector.handle_observation(_sample_observation())
    assert collector.active_test_run_id == "run-1"
    collector.handle_observation(
        _sample_observation(route="home", method="GET", status_code=200)
    )
    collector.flush()
    rows = database.fetch_collected_events()
    by_endpoint = {row.endpoint: row for row in rows}
    assert by_endpoint["login"].test_run_id == "run-2"
    assert by_endpoint["home"].test_run_id == "run-1"
    collector.set_active_test_run(None)
    assert collector.active_test_run_id is None

    with pytest.raises(ValueError):
        collector.collect_for_test_run("missing").__enter__()
    assert collector.active_test_run_id is None
    collector.close()


def test_collector_batch_flush_survives_duplicate_event_ids(tmp_path: Path) -> None:
    database = TelemetryDatabase(tmp_path / "dupes.db")
    collector = DemoTelemetryCollector(
        database,
        event_id_factory=lambda observation: "same-event-id",
        batch_size=2,
    )
    collector.handle_observation(_sample_observation())
    collector.handle_observation(_sample_observation(route="home", method="GET"))
    assert database.count_collected_events() == 1
    assert collector.pending_count() == 0
    collector.close()


class _DemoServerFixture:
    def __init__(self, db_path: Path) -> None:
        self.database = TelemetryDatabase(db_path)
        self.instrumentation = RequestInstrumentation()
        self.collector = DemoTelemetryCollector(
            self.database,
            instrumentation=self.instrumentation,
            batch_size=2,
        )
        self.server = create_demo_server(
            "127.0.0.1",
            0,
            application=DemoApplication(),
            instrumentation=self.instrumentation,
        )
        self.host, self.port = self.server.server_address
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.05},
            daemon=True,
        )

    def __enter__(self) -> _DemoServerFixture:
        self.thread.start()
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.collector.close()

    def request(
        self,
        method: str,
        path: str,
        *,
        body: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], str]:
        connection = http.client.HTTPConnection(self.host, self.port, timeout=5)
        try:
            request_headers = dict(headers or {})
            payload = None
            if body is not None:
                payload = body.encode("utf-8")
                request_headers.setdefault(
                    "Content-Type", "application/x-www-form-urlencoded"
                )
            connection.request(method, path, body=payload, headers=request_headers)
            response = connection.getresponse()
            raw = response.read().decode("utf-8", errors="replace")
            headers_out = {key.lower(): value for key, value in response.getheaders()}
            return response.status, headers_out, raw
        finally:
            connection.close()


def test_real_demo_requests_collect_safe_rows_without_secrets(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "live.db"
    with _DemoServerFixture(db_path) as fixture:
        status, _, _ = fixture.request("GET", "/")
        assert status == 200
        password = "synthetic-analyst-pass"
        form = urlencode(
            {
                "username": "demo_analyst",
                "password": password,
            }
        )
        login_status, login_headers, _ = fixture.request(
            "POST", "/login", body=form
        )
        assert login_status == 303
        set_cookie = login_headers["set-cookie"]
        cookie_value = set_cookie.split(";", 1)[0]
        assert cookie_value.startswith("demo_session=")
        token = cookie_value.split("=", 1)[1]
        cookies = {"Cookie": cookie_value}

        status, _, dashboard_html = fixture.request(
            "GET", "/dashboard", headers=cookies
        )
        assert status == 200
        csrf_match = re.search(
            r'name="csrf_token" value="([^"]+)"', dashboard_html
        )
        assert csrf_match is not None
        csrf_token = csrf_match.group(1)

        status, _, search_html = fixture.request(
            "GET", "/search?q=privacy", headers=cookies
        )
        assert status == 200
        assert "Demo session privacy basics" in search_html

        display_name = "Collected Secret Name"
        bio = "Collected Secret Bio"
        profile_form = urlencode(
            {
                "csrf_token": csrf_token,
                "display_name": display_name,
                "bio": bio,
            }
        )
        status, _, profile_html = fixture.request(
            "POST", "/profile", body=profile_form, headers=cookies
        )
        assert status == 200
        assert "Profile saved." in profile_html

        bad_password = "wrong-secret-password"
        status, _, _ = fixture.request(
            "POST",
            "/login",
            body=urlencode(
                {"username": "demo_analyst", "password": bad_password}
            ),
        )
        assert status == 401
        assert fixture.collector.pending_count() in (0, 1)

    database = TelemetryDatabase(db_path)
    rows = database.fetch_collected_events()
    assert len(rows) == 6
    assert database.count_events() == 6
    assert all(row.test_run_id is None for row in rows)
    assert {row.endpoint for row in rows} == {
        "home",
        "login",
        "dashboard",
        "search",
        "profile",
    }
    assert {(row.endpoint, row.http_method) for row in rows} == {
        ("home", "GET"),
        ("login", "POST"),
        ("dashboard", "GET"),
        ("search", "GET"),
        ("profile", "POST"),
    }
    statuses = [row.response_status for row in rows]
    assert 401 in statuses
    assert statuses.count(200) >= 4
    error_rows = [row for row in rows if row.response_status >= 400]
    assert error_rows and all(row.error_count == 1 for row in error_rows)
    assert all(row.request_volume == 1 for row in rows)
    assert all(row.response_time_ms > 0.0 for row in rows)
    assert all(0.0 <= row.cpu_utilization_pct <= 100.0 for row in rows)
    assert all(0.0 <= row.memory_utilization_pct <= 100.0 for row in rows)

    # Every text value stored in every SQLite table must be free of secrets.
    with sqlite3.connect(db_path) as connection:
        table_names = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        ]
        stored_text = []
        for table_name in table_names:
            for row in connection.execute(f"SELECT * FROM {table_name}").fetchall():
                stored_text.append(str(row))
    dump = "\n".join(stored_text)
    for secret in (
        password,
        bad_password,
        token,
        csrf_token,
        "demo_analyst",
        display_name,
        bio,
        "privacy",
    ):
        assert secret not in dump


def test_collection_cli_runs_server_and_flushes_on_interrupt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_path = tmp_path / "cli.db"
    created: dict[str, object] = {}

    class FakeServer:
        server_port = 9999

        def serve_forever(self) -> None:
            raise KeyboardInterrupt

        def server_close(self) -> None:
            created["closed"] = True

    def fake_create(host, port, *, application, instrumentation):
        created["host"] = host
        created["port"] = port
        created["application"] = application
        created["instrumentation"] = instrumentation
        return FakeServer()

    monkeypatch.setattr(collection_cli, "create_demo_server", fake_create)
    exit_code = collection_cli.main(
        ["--db", str(db_path), "--host", "127.0.0.1", "--port", "9001"]
    )
    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Synthetic demo listening on http://127.0.0.1:9999" in output
    assert "Collected demo telemetry flush complete" in output
    assert created["host"] == "127.0.0.1"
    assert created["port"] == 9001
    assert isinstance(created["instrumentation"], RequestInstrumentation)
    assert created["closed"] is True
    assert TelemetryDatabase(db_path).schema_version() == CURRENT_SCHEMA_VERSION


def test_collection_package_does_not_modify_demo_app_package() -> None:
    project_root = Path(__file__).resolve().parents[1]
    demo_source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted((project_root / "src" / "demo_app").glob("*.py"))
    )
    assert "src.collection" not in demo_source
    assert "src.data.storage" not in demo_source
    assert "sqlite3" not in demo_source
