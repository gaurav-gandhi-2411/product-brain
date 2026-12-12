"""#6603: the 26.11 MySQL migration aborts on MariaDB with `Unknown column 'IS_VISIBLE'`.

Database c1 is upgraded 0.30.0 (R1) -> 0.31.0 (R2) -> 26.11.1. Database c2 goes 0.31.0 -> 26.11.2
as the control: a failed 26.11.1 run leaves c1 half migrated, so 26.11.2 needs a clean copy.
The bug is expected only at the 26.11.1 step, so this is a regression that appears after R2.
Containers are pbt-db and pbt-m-*; stop them with `docker stop`, remove them separately.
"""

from __future__ import annotations

import subprocess
import time
import urllib.request

from common import Recorder

DB_PW = "pbt-local-test-pw-1"  # local test credential, ephemeral container only
DB_PORT = 3307
# (observation label, image tag, host port, database)
STEPS = [
    ("r1", "0.30.0", 5291, "c1"),
    ("r2", "0.31.0", 5292, "c1"),
    ("26.11.1", "26.11.1", 5293, "c1"),
    ("ctl-r2", "0.31.0", 5295, "c2"),
    ("26.11.2", "26.11.2", 5294, "c2"),
]


def sh(*args: str) -> str:
    out = subprocess.run(args, check=False, capture_output=True, text=True, encoding="utf-8")
    return (out.stdout + out.stderr).strip()


def healthy(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://localhost:{port}/healthz", timeout=3) as resp:
            return resp.status == 200
    except OSError:
        return False


def start_db() -> None:
    sh(
        "docker",
        "run",
        "-d",
        "--name",
        "pbt-db",
        "-p",
        f"{DB_PORT}:3306",
        "-e",
        f"MARIADB_ROOT_PASSWORD={DB_PW}",
        "mariadb:11.4.13",
    )
    for _ in range(60):
        if "alive" in sh("docker", "exec", "pbt-db", "mariadb-admin", f"-p{DB_PW}", "ping"):
            break
        time.sleep(2)
    for db in ("c1", "c2"):
        sh(
            "docker",
            "exec",
            "pbt-db",
            "mariadb",
            f"-p{DB_PW}",
            "-e",
            f"CREATE DATABASE IF NOT EXISTS {db}",
        )


def run_step(label: str, tag: str, port: int, db: str) -> tuple[str, str]:
    name = "pbt-m-" + label.replace(".", "")
    dsn = f"root:{DB_PW}@tcp(host.docker.internal:{DB_PORT})/{db}"
    sh(
        "docker",
        "run",
        "-d",
        "--name",
        name,
        "--add-host",
        "host.docker.internal:host-gateway",
        "-p",
        f"{port}:5230",
        "-e",
        "MEMOS_DRIVER=mysql",
        "-e",
        f"MEMOS_DSN={dsn}",
        f"neosmemo/memos:{tag}",
    )
    for _ in range(30):
        if healthy(port):
            sh("docker", "stop", name)
            return "works", "healthz 200"
        if "false" in sh("docker", "inspect", "-f", "{{.State.Running}}", name):
            break
        time.sleep(2)
    logs = sh("docker", "logs", "--tail", "6", name)
    line = next((x for x in logs.splitlines() if "memos failed" in x), logs[-300:])
    sh("docker", "stop", name)
    return "fails", line


def main() -> None:
    rec = Recorder()
    start_db()
    for label, tag, port, db in STEPS:
        verdict, detail = run_step(label, tag, port, db)
        # the migration error names the failing file late in the line, so keep the tail
        shown = detail if verdict == "works" else detail[-210:]
        rec.rec(
            f"obs-6603-{label}",
            label,
            f"start neosmemo/memos:{tag} on MariaDB 11.4.13, db {db}",
            200 if verdict == "works" else 0,
            shown,
            note=verdict,
        )
    rec.save()


if __name__ == "__main__":
    main()
