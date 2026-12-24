"""Run the local demo app with automatic SQLite telemetry collection."""

from __future__ import annotations

import argparse

from src.collection import DemoTelemetryCollector
from src.data.storage import DEFAULT_DATABASE_PATH, TelemetryDatabase
from src.demo_app.instrumentation import RequestInstrumentation
from src.demo_app.server import (
    DEFAULT_DEMO_HOST,
    DEFAULT_DEMO_PORT,
    LOCAL_BIND_HOSTS,
    create_demo_server,
)
from src.demo_app.state import DemoApplication


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Run the synthetic demo app and collect privacy-safe request "
            "telemetry into local SentinelLens SQLite storage."
        )
    )
    parser.add_argument(
        "--host",
        default=DEFAULT_DEMO_HOST,
        choices=sorted(LOCAL_BIND_HOSTS),
    )
    parser.add_argument("--port", type=int, default=DEFAULT_DEMO_PORT)
    parser.add_argument(
        "--db",
        default=str(DEFAULT_DATABASE_PATH),
        help="Local SQLite database path for collected demo telemetry.",
    )
    args = parser.parse_args(argv)

    database = TelemetryDatabase(args.db)
    instrumentation = RequestInstrumentation()
    collector = DemoTelemetryCollector(
        database,
        instrumentation=instrumentation,
    )
    server = create_demo_server(
        args.host,
        args.port,
        application=DemoApplication(),
        instrumentation=instrumentation,
    )
    print(
        f"Synthetic demo listening on http://{args.host}:{server.server_port} "
        f"(collecting privacy-safe telemetry into {database.db_path})",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        summary = collector.close()
        server.server_close()
        print(
            f"Collected demo telemetry flush complete: "
            f"{summary.inserted} inserted, {summary.skipped} skipped",
            flush=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
