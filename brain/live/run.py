from __future__ import annotations

import json
import sqlite3
import time
from typing import Any

from brain.db import ROOT
from brain.live import conflicts, containers, probe, uiprobes
from brain.live.records import (
    clear_live,
    insert_observation,
    insert_probe,
    insert_screenshot,
)
from brain.live.seed import seed

RAW = ROOT / "data" / "raw"
MODES = ("pub", "priv")


def run(
    con: sqlite3.Connection, release: str, keep: bool = False, with_crawl: bool = True,
) -> dict[str, Any]:  # fmt: skip
    """containers -> seed -> probe -> crawl -> db. Idempotent: clears this release's live rows."""
    t0 = time.time()
    RAW.mkdir(parents=True, exist_ok=True)
    specs = {m: containers.spec_for(release, m) for m in MODES}
    seeds: dict[str, Any] = {}
    obs: list[dict[str, Any]] = []
    shots: list[dict[str, Any]] = []
    started: list[containers.Spec] = []
    try:
        for m in MODES:
            containers.start(specs[m])
            started.append(specs[m])
            # R2 has no env switch for public mode, so pub gets the ACCESS setting flip
            seeds[m] = seed(specs[m].base, public_access=(m == "pub" and release != "R1"))
        (RAW / f"seed_{release}.json").write_text(json.dumps(seeds, indent=1), encoding="utf-8")
        for m in MODES:
            obs += probe.run_probes(release, m, specs[m].base, seeds[m])
        (RAW / f"obs_{release}.json").write_text(json.dumps(obs, indent=1), encoding="utf-8")
        if with_crawl:
            from brain.live import crawl

            shots = crawl.run_crawl(release, specs, seeds)
            obs += uiprobes.file_obs(release, shots)
            (RAW / f"obs_{release}.json").write_text(json.dumps(obs, indent=1), encoding="utf-8")
    finally:
        if not keep:
            # check first, in its own call; then remove only what I started
            print("containers before cleanup:", containers.list_mine())
            for s in started:
                containers.stop_and_remove(s)
            print("containers after cleanup:", containers.list_mine())

    clash = {o["id"] for o in obs} & {s["id"] for s in shots}
    if clash:
        raise ValueError(f"observation ids collide with screenshot ids: {sorted(clash)}")
    clear_live(con, release)
    for o in obs:
        insert_observation(con, o)
    for s in shots:
        insert_screenshot(con, s)
    probes = probe.derive_probes(obs) + uiprobes.derive_ui_probes(shots)
    found = conflicts.detect(release, obs, shots, probes)
    probes += [c["probe"] for c in found]
    (RAW / f"doc_conflicts_{release}.json").write_text(
        json.dumps([{k: v for k, v in c.items() if k != "probe"} for c in found], indent=1),
        encoding="utf-8",
    )
    when = {o["id"]: o["at"] for o in obs} | {s["id"]: s["at"] for s in shots}
    for p in probes:
        # R1 stamped every probe with one batch time; a probe is as old as its newest evidence
        at = max((when[i] for i in p["sources"] if i in when), default=None)
        insert_probe(con, release=release, question=p["question"], sources=p["sources"],
                     result=p["result"], at=at)  # fmt: skip
    con.commit()
    by_result: dict[str, int] = {}
    for p in probes:
        by_result[p["result"]] = by_result.get(p["result"], 0) + 1
    return {
        "observations": len(obs), "screenshots": len(shots), "probes": by_result,
        "wall_s": round(time.time() - t0, 1),
    }  # fmt: skip
