from __future__ import annotations

import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from brain.db import load_yaml

# Fixed host ports per release and mode. R2 is wired for M4 and not started in M1b.
PORTS = {"R1": {"pub": 5251, "priv": 5252}, "R2": {"pub": 5261, "priv": 5262}}
PREFIX = "pbl-"


@dataclass(frozen=True)
class Spec:
    release: str
    mode: str  # pub or priv
    name: str
    port: int
    image: str
    env: dict[str, str]

    @property
    def base(self) -> str:
        return f"http://localhost:{self.port}"


def spec_for(release: str, mode: str) -> Spec:
    port = PORTS[release][mode]
    env: dict[str, str] = {}
    if mode == "pub" and release == "R1":
        # AllowAnonymous() at R1 is just "instance url is set". R2 has its own ACCESS setting,
        # which the seed flips; a fresh R2 data dir with the url set already starts PUBLIC, so the
        # url is left off to make the flip do the work
        env["MEMOS_INSTANCE_URL"] = f"http://localhost:{port}"
    return Spec(
        release, mode, f"{PREFIX}{release.lower()}-{mode}", port,
        load_yaml("releases.yaml")[release]["image"], env,
    )  # fmt: skip


def docker(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=check)


def list_mine() -> list[str]:
    out = docker("ps", "-a", "--format", "{{.Names}}").stdout
    return [n for n in out.split() if n.startswith(PREFIX)]


def wait_ready(base: str, timeout_s: float = 60.0) -> None:
    end = time.time() + timeout_s
    while time.time() < end:
        try:
            with urllib.request.urlopen(f"{base}/healthz", timeout=2) as r:
                if r.status == 200:
                    return
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(0.5)
    raise TimeoutError(f"{base}/healthz not ready after {timeout_s}s")


def start(spec: Spec) -> None:
    if spec.name in list_mine():
        raise RuntimeError(f"{spec.name} already exists; stop it first")
    args = ["run", "-d", "--name", spec.name, "-p", f"{spec.port}:5230"]
    for k, v in spec.env.items():
        args += ["-e", f"{k}={v}"]
    docker(*args, spec.image)  # no volume: data dies with the container
    wait_ready(spec.base)


def stop_and_remove(spec: Spec) -> None:
    """Callers list containers with list_mine() as a separate step first."""
    if not spec.name.startswith(PREFIX):
        raise ValueError("refusing to touch a container that is not mine")
    docker("stop", spec.name, check=False)
    docker("rm", spec.name, check=False)
