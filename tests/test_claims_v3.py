from __future__ import annotations

import hashlib
import importlib.util
from pathlib import Path

import pytest

from brain import claims, claims_v3, judge, llm

ROOT = Path(__file__).resolve().parent.parent


def test_vote_rule() -> None:
    assert claims_v3.vote(["yes", "yes", "no"]) == 1.0
    assert claims_v3.vote(["yes", "no", "no"]) == 0.0
    assert claims_v3.vote(["yes", "no"]) == 0.5  # two judges, a split
    assert claims_v3.vote(["yes", None]) == 1.0  # a missing verdict is left out
    assert claims_v3.vote([None, None]) is None
    assert claims_v3.vote([]) is None


def test_fleiss_known_values() -> None:
    # perfect agreement with variance in the labels
    assert claims_v3.fleiss_kappa([[3, 0], [0, 3], [3, 0], [0, 3]]) == 1.0
    # three raters, split on every item: kappa below zero
    assert claims_v3.fleiss_kappa([[2, 1], [1, 2], [2, 1], [1, 2]]) == pytest.approx(-0.333, abs=1e-3)
    # two raters equals Scott's pi: 10 items, agree on 8 (5 yes, 3 no), 2 split
    rows = [[2, 0]] * 5 + [[0, 2]] * 3 + [[1, 1]] * 2
    po = 0.8
    pe = 0.6**2 + 0.4**2
    assert claims_v3.fleiss_kappa(rows) == pytest.approx((po - pe) / (1 - pe), abs=1e-3)
    assert claims_v3.fleiss_kappa([]) is None
    assert claims_v3.fleiss_kappa([[2, 0], [2, 0]]) is None  # no variance


def test_answer_result_uses_precheck_then_vote() -> None:
    per = {
        "haiku": ["yes", "no", "yes", "no"],
        "qwen": ["yes", "yes", "no", "no"],
        "llama": [None, "no", "no", "no"],
    }
    pre = ["no", None, None, None]  # claim 0 settled by the pre-check, llama skipped it
    r = claims_v3.answer_result_v3(per, pre, ["haiku", "qwen", "llama"])
    assert r["consensus"] == [0.0, 0.0, 0.0, 0.0]
    assert r["n_prechecked"] == 1 and r["n_judged"] == 4
    r2 = claims_v3.answer_result_v3(per, pre, ["haiku", "qwen"])
    assert r2["consensus"] == [0.0, 0.5, 0.5, 0.0]  # two judges: a split is 0.5
    assert r2["fraction"] == pytest.approx(0.25)
    assert r2["correct"] is False
    assert r2["judge_fraction"]["haiku"] == pytest.approx(1 / 3)  # over judge-scored claims only


def test_calibration_stats_and_pass_threshold() -> None:
    items = [{"expected": "yes", "type": "positive"}] * 5 + [
        {"expected": "no", "type": "swap"}
    ] * 5
    perfect = claims_v3.calibration_stats(items, ["yes"] * 5 + ["no"] * 5)
    assert perfect["accuracy"] == 1.0 and perfect["passed"]
    always_yes = claims_v3.calibration_stats(items, ["yes"] * 10)
    assert always_yes["accuracy"] == 0.5 and not always_yes["passed"]
    assert always_yes["yes_rate_positives"] == 1.0 and always_yes["yes_rate_negatives"] == 1.0
    edge = claims_v3.calibration_stats(items, ["yes"] * 5 + ["no"] * 4 + [None])
    assert edge["unanswered"] == 1 and edge["correct"] == 9 and edge["accuracy"] == 0.9
    sub = claims_v3.calibration_stats(items, ["yes"] * 5 + ["no"] * 3 + [None, None])
    assert sub["accuracy"] == 0.8 and not sub["passed"]


def test_agreement_v3_pairs_and_fleiss() -> None:
    def res(h: list[str], q: list[str], n: list[str], pre: list[str | None]) -> dict[str, object]:
        per = {"haiku": h, "qwen": q, "llama": n}
        r = claims_v3.answer_result_v3(per, pre, ["haiku", "qwen", "llama"])
        return r

    r = res(["yes", "no", "yes", "no"], ["yes", "no", "no", "no"], ["yes", "no", "yes", "yes"],
            [None] * 4)  # fmt: skip
    a = claims_v3.agreement_v3({"x": {"q-1": r}}, ["haiku", "llama", "qwen"],
                               ["haiku", "llama", "qwen"])  # fmt: skip
    assert a["claim"]["n"] == 4
    assert a["claim"]["pairwise"]["haiku-llama"]["raw"] == 0.75
    assert a["claim"]["fleiss_passing"] is not None
    assert a["answer"]["n"] == 1


def test_calibration_file_is_frozen_and_balanced() -> None:
    items = claims_v3.load_calibration()  # raises when the hash differs
    assert len(items) == 40
    assert sum(i["expected"] == "yes" for i in items) == 20
    assert {i["type"] for i in items} == {"positive", "swap", "unrelated"}
    for i in items:
        if i["expected"] == "yes":
            assert i["claim"] in i["answer"]  # near-verbatim means verbatim here
        else:
            assert i["claim"] not in i["answer"]


def test_calibration_builder_is_deterministic() -> None:
    spec = importlib.util.spec_from_file_location(
        "build_cal", ROOT / "scripts" / "build_calibration_claims.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    a, b = mod.render(), mod.render()
    assert a == b
    want = hashlib.sha256(a.replace("\r\n", "\n").encode("utf-8")).hexdigest()
    assert claims.frozen_hash(ROOT / "eval" / "calibration_claims.yaml") == want


def _load_script(name: str):  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_calibration_v2_is_frozen_and_filler_free() -> None:
    mod = _load_script("build_calibration_claims")
    text = mod.render(False)
    want = (ROOT / "eval" / "FROZEN_CALIB_CLAIMS_V2").read_text(encoding="utf-8").split()[0]
    assert hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest() == want
    v1 = {i["id"]: i for i in mod.build(True)["items"]}
    v2 = {i["id"]: i for i in mod.build(False)["items"]}
    assert v1.keys() == v2.keys()
    for k, i in v2.items():
        assert i["claim"] == v1[k]["claim"] and i["expected"] == v1[k]["expected"]
        assert "A related question" not in i["answer"]
        assert i["answer"] in v1[k]["answer"]


def test_agreement_line_skips_prechecked_and_missing() -> None:
    mod = _load_script("run_calibration_v2")
    v = {"haiku": ["yes", "yes", "no", None, "no"], "qwen": ["yes", "no", "no", "yes", "yes"]}
    got = mod.agreement_line(v, [None, None, None, None, "no"])
    assert got["n_compared"] == 3 and got["n_prechecked"] == 1
    assert got["raw_agreement"] == pytest.approx(2 / 3)


def test_calibration_refuses_a_changed_file(tmp_path: Path) -> None:
    f = tmp_path / "cal.yaml"
    f.write_text("items: []\n", encoding="utf-8")
    h = tmp_path / "H"
    h.write_text("0" * 64, encoding="utf-8")
    with pytest.raises(claims.ClaimsFrozenError):
        claims_v3.load_calibration(f, h)


def test_dev_fix_compare_is_paired() -> None:
    spec = importlib.util.spec_from_file_location(
        "dev_fixes", ROOT / "scripts" / "dev_fixes_v3.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    before = {"a": 0.5, "b": 0.5, "c": 0.2, "only_before": 1.0}
    after = {"a": 0.25, "b": 0.75, "c": 0.2, "only_after": 0.0}
    c = mod.compare(before, after)
    assert c["n"] == 3 and (c["up"], c["down"]) == (1, 1)
    assert c["diff"] == pytest.approx(0.0)
    assert c["before"] == pytest.approx(0.4) and c["after"] == pytest.approx(0.4)
    ans = {"3a@R2": {"q-1": {"split": "dev", "fraction": 0.3, "v2": {"fraction": 0.5}},
                     "q-2": {"split": "test", "fraction": 0.9, "v2": {"fraction": 0.9}}}}  # fmt: skip
    assert mod.fractions(ans, "3a", "v3") == {"q-1": 0.3}
    assert mod.fractions(ans, "3a", "v2") == {"q-1": 0.5}


def test_ollama_model_is_part_of_the_cache_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "c")
    monkeypatch.setattr(llm, "LOG_PATH", tmp_path / "log.jsonl")
    seen: list[str] = []

    def post(body: dict[str, object]) -> dict[str, object]:
        seen.append(str(body["model"]))
        return {"response": f"from {body['model']}"}

    assert llm.ollama_call("p", post=post) == f"from {llm.OLLAMA_MODEL}"
    assert llm.ollama_call("p", judge.LLAMA_MODEL, post=post) == f"from {judge.LLAMA_MODEL}"
    assert llm.ollama_call("p", judge.LLAMA_MODEL, post=post) == f"from {judge.LLAMA_MODEL}"  # hit
    assert seen == [llm.OLLAMA_MODEL, judge.LLAMA_MODEL]
    assert set(judge.JUDGES3) == {"haiku", "qwen", "llama"}
    assert set(judge.JUDGES) == {"haiku", "qwen"}
