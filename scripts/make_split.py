from __future__ import annotations

import random
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
TEST_SHARE = 0.35  # gives 22 of 62 with the per-kind floor below
MIN_TEST_PER_KIND = 2


def make_split(questions: list[dict], seed: int = 42) -> dict[str, list[str]]:
    """Stratified by kind. Ids are sorted before shuffling so the file order cannot matter."""
    rng = random.Random(seed)
    by_kind: dict[str, list[str]] = defaultdict(list)
    for q in questions:
        by_kind[q["kind"]].append(q["id"])
    dev: list[str] = []
    test: list[str] = []
    for kind in sorted(by_kind):
        ids = sorted(by_kind[kind])
        rng.shuffle(ids)
        n_test = max(MIN_TEST_PER_KIND, round(len(ids) * TEST_SHARE))
        test += ids[:n_test]
        dev += ids[n_test:]
    return {"dev": sorted(dev), "test": sorted(test)}


def main() -> None:
    qs = yaml.safe_load((ROOT / "eval" / "questions.yaml").read_text(encoding="utf-8"))["questions"]
    split = make_split(qs)
    header = (
        "# Deterministic split of the frozen questions, stratified by kind, random.Random(42).\n"
        "# Prompts, routing heuristics and thresholds may be tuned looking at dev outputs only.\n"
        "# The test split is run once at the very end and its answers are not read.\n"
        "# Regenerate with scripts/make_split.py; do not edit by hand.\n"
    )
    body = yaml.safe_dump(split, sort_keys=True, default_flow_style=False)
    (ROOT / "eval" / "split.yaml").write_text(header + body, encoding="utf-8", newline="\n")
    print({k: len(v) for k, v in split.items()})


if __name__ == "__main__":
    main()
