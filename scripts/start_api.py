"""Prepare the persistent data directory, then run the API without root privileges."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_UID = 10001
APP_GID = 10001


def main() -> None:
    data_dir = Path(os.getenv("DATA_DIR", "data"))
    data_dir.mkdir(parents=True, exist_ok=True)

    if hasattr(os, "geteuid") and os.geteuid() == 0:
        os.chown(data_dir, APP_UID, APP_GID)
        os.setgroups([APP_GID])
        os.setgid(APP_GID)
        os.setuid(APP_UID)

    try:
        port = int(os.getenv("PORT", "8000"))
    except ValueError as exc:
        raise SystemExit("PORT must be an integer.") from exc
    if not 1 <= port <= 65535:
        raise SystemExit("PORT must be between 1 and 65535.")

    command = [
        sys.executable,
        "main.py",
        "api",
        "--host",
        "0.0.0.0",
        "--port",
        str(port),
    ]
    os.execv(sys.executable, command)


if __name__ == "__main__":
    main()
