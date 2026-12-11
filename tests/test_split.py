from __future__ import annotations

import importlib.util
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def _load_questions() -> list[dict]:
    p = ROOT / "eval" / "questions.yaml"
    return yaml.safe_load(p.read_text(encoding="utf-8"))["questions"]


def _split() -> dict[str, list[str]]:
    return yaml.safe_load((ROOT / "eval" / "split.yaml").read_text(encoding="utf-8"))


def test_split_covers_every_question_once() -> None:
    qs = _load_questions()
    s = _split()
    assert set(s["dev"]).isdisjoint(s["test"])
    assert sorted(s["dev"] + s["test"]) == sorted(q["id"] for q in qs)


def test_split_sizes_and_stratification() -> None:
    qs = {q["id"]: q["kind"] for q in _load_questions()}
    s = _split()
    assert 20 <= len(s["test"]) <= 24
    per_kind = Counter(qs[i] for i in s["test"])
    assert all(per_kind[k] >= 2 for k in set(qs.values()))


def test_split_is_reproducible_from_script() -> None:
    spec = importlib.util.spec_from_file_location("make_split", ROOT / "scripts" / "make_split.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.make_split(_load_questions()) == _split()
