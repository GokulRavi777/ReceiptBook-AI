"""Task runner for ReceiptBooks AI (Windows-friendly alternative to Makefile).

Usage:
    python tasks.py setup
    python tasks.py seed
    python tasks.py test
    python tasks.py eval
    python tasks.py run
    python tasks.py demo-reset
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent


def cmd_setup() -> int:
    return subprocess.call([sys.executable, "-m", "pip", "install", "-r", str(ROOT_DIR / "requirements.txt")])


def cmd_seed() -> int:
    from core.seed import seed_database

    res = seed_database(reset=False)
    print(json.dumps(res, indent=2))
    return 0


def cmd_demo_reset() -> int:
    from core.seed import seed_database

    res = seed_database(reset=True)
    print(json.dumps(res, indent=2))
    return 0


def cmd_test() -> int:
    return subprocess.call([sys.executable, "-m", "pytest", "-v"], cwd=str(ROOT_DIR))


def cmd_eval() -> int:
    from core.seed import seed_database
    from eval.run_eval import run_full_evaluation

    seed_database(reset=False)
    report = run_full_evaluation()
    print(json.dumps({
        "ablation": report["ablation"],
        "ask_books_qa": report["ask_books_qa"],
        "forecast_backtest": report["forecast_backtest"],
        "month_close_time": report["month_close_time"],
    }, indent=2))
    return 0


def _find_free_port(preferred: int = 8001) -> int:
    import os
    import socket

    env_port = os.getenv("PORT")
    if env_port:
        return int(env_port)
    for port in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return preferred


def _find_free_port(preferred: int = 8000) -> int:
    import os
    import socket

    env_port = os.getenv("PORT")
    if env_port:
        return int(env_port)
    for port in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return preferred


def cmd_run() -> int:
    port = _find_free_port(8001)
    print(f"Starting ReceiptBooks AI at http://127.0.0.1:{port}")
    port = _find_free_port(8000)
    print(f"Starting ReceiptBooks AI at http://127.0.0.1:{port}")
    return subprocess.call(
        [sys.executable, "-m", "uvicorn", "api.server:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(ROOT_DIR),
    )


def cmd_streamlit() -> int:
    return subprocess.call(
        [sys.executable, "-m", "streamlit", "run", str(ROOT_DIR / "app" / "main.py")],
        cwd=str(ROOT_DIR),
    )


def cmd_pg_sync() -> int:
    import getpass
    import os
    from core.pg_export import sync_sqlite_to_postgres

    pw = os.getenv("PG_PASSWORD") or getpass.getpass("PostgreSQL password for user 'postgres': ")
    counts = sync_sqlite_to_postgres(
        host=os.getenv("PG_HOST", "localhost"),
        port=int(os.getenv("PG_PORT", "5432")),
        dbname=os.getenv("PG_DB", "receiptbooks"),
        user=os.getenv("PG_USER", "postgres"),
        password=pw,
    )
    print(json.dumps(counts, indent=2))
    return 0


COMMANDS = {
    "setup": cmd_setup,
    "seed": cmd_seed,
    "test": cmd_test,
    "eval": cmd_eval,
    "run": cmd_run,
    "streamlit": cmd_streamlit,
    "pg-sync": cmd_pg_sync,
    "demo-reset": cmd_demo_reset,
}


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(f"Usage: python tasks.py [{'|'.join(COMMANDS.keys())}]")
        return 1
    return COMMANDS[sys.argv[1]]()


if __name__ == "__main__":
    raise SystemExit(main())
