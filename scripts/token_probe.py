"""Measure input tokens per `claude -p` call, old flags vs the flags brain/llm.py uses now.

Runs 3 identical tiny calls per (model, variant) and writes out/token_probe.json.
Usage: .venv/Scripts/python.exe scripts/token_probe.py
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "out" / "token_probe.json"
CLEAN = ["--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands"]


def one(model: str, variant: str, i: int) -> dict:
    argv = ["claude", "-p", "--model", model, "--output-format", "json", "--no-session-persistence",
            "--tools", "", "--system-prompt", "Answer in one word."]
    cwd = None
    if variant == "new":
        argv += CLEAN
        cwd = tempfile.mkdtemp(prefix="tokprobe_")
    p = subprocess.run(argv, check=False, input=f"Reply with the single word ok. Run {i}.", capture_output=True,
                       text=True, cwd=cwd, timeout=240)
    try:
        d = json.loads(p.stdout)
    except ValueError:
        return {"model": model, "variant": variant, "run": i, "error": p.stderr[:200]}
    u = d.get("usage", {})
    total = (u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
             + u.get("cache_read_input_tokens", 0))
    return {"model": model, "variant": variant, "run": i, "input_tokens_total": total,
            "output_tokens": u.get("output_tokens"), "is_error": d.get("is_error")}


def main() -> None:
    rows = [one(m, v, i) for m in ("haiku", "sonnet") for v in ("old", "new") for i in range(3)]
    OUT.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
