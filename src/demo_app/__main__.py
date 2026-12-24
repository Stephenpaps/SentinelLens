"""Run the local synthetic demo app with ``python -m src.demo_app``."""

from __future__ import annotations

import argparse

from src.demo_app.server import (
    DEFAULT_DEMO_HOST,
    DEFAULT_DEMO_PORT,
    LOCAL_BIND_HOSTS,
    run_demo_server,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the local synthetic SentinelLens demo web application."
    )
    parser.add_argument(
        "--host",
        default=DEFAULT_DEMO_HOST,
        choices=sorted(LOCAL_BIND_HOSTS),
    )
    parser.add_argument("--port", type=int, default=DEFAULT_DEMO_PORT)
    args = parser.parse_args(argv)
    run_demo_server(args.host, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
