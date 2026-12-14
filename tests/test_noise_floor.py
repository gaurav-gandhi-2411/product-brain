from __future__ import annotations

import importlib.util
import json
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "noise_floor", Path(__file__).resolve().parents[1] / "scripts" / "noise_floor.py"
)
nf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(nf)


def test_noise_floor_counts():
    res = {"answers": {
        "a": {"q1": {"correct": True, "fraction": 0.8}, "q2": {"correct": False, "fraction": 0.2},
              "q3": {"correct": False, "fraction": 0.5}},
        "b": {"q1": {"correct": False, "fraction": 0.6}, "q2": {"correct": False, "fraction": 0.4},
              "q3": {"correct": False, "fraction": 0.5}},
    }}  # fmt: skip
    r = nf.noise_floor(res, "a", "b")
    assert r["n"] == 3 and r["flips"] == 1
    assert abs(r["mean_abs_fraction_diff"] - (0.2 + 0.2 + 0.0) / 3) < 1e-9
    assert abs(r["mean_signed_delta"] - 0.0) < 1e-9


def test_text_identical(tmp_path):
    def w(d, rows):
        d.mkdir()
        (d / "answers.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")

    w(tmp_path / "a", [{"qid": "q1", "answer_line": "x", "claims": [{"text": "c"}]},
                       {"qid": "q2", "answer_line": "y", "claims": []}])  # fmt: skip
    w(tmp_path / "b", [{"qid": "q1", "answer_line": "x", "claims": [{"text": "c"}]},
                       {"qid": "q2", "answer_line": "z", "claims": []}])  # fmt: skip
    r = nf.text_identical(tmp_path / "a", tmp_path / "b")
    assert r["n_common"] == 2 and r["line_identical"] == 1 and r["line_and_claims_identical"] == 1
