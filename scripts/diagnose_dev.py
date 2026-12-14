"""Dev-split diagnosis of the m6 runs. Writes out/diagnosis_dev.json.

Only questions in the dev list of eval/split.yaml are ever read: every loader filters by qid
before it keeps a row, so test-split answers, traces and scores never enter memory.

Run: .venv/Scripts/python.exe scripts/diagnose_dev.py [--dump]
--dump prints the dev failures (question, gold claims, answer, gold-evidence hits) for manual
classification. The manual labels live in LABELS below; the script refuses to write the json
if a failure has no label, so the counts in docs/diagnosis.md always match the labels.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
THRESHOLD = 0.7
# label -> (run dir, results_claims label, release scope of the run)
RUNS = {
    "full@R2": ("m6_r2_full", "full@R2"),
    "no-graph@R2": ("m6_r2_nograph", "no-graph@R2"),
    "no-live@R2": ("m6_r2_nolive", "no-live@R2"),
    "no-memory@R2": ("m6_r2_nomemory", "no-memory@R2"),
    "full@R1": ("m6_r1_full", "full@R1"),
}
ROUTES = ("graph", "text", "image", "code_rg", "live")
CLASSES = (
    "retrieval_miss", "wrong_release", "over_unknown", "missed_conflict", "judge_error", "other",
)

# Manual classification of every dev failure (fraction < 0.7), read by hand from the answer, the
# gold claims, the verdicts and the trace. Rules are in docs/diagnosis.md. (label, qid) -> (class, note)
R2, R1 = "full@R2", "full@R1"
LABELS: dict[tuple[str, str], tuple[str, str]] = {
    (R2, "q-006"): ("other", "wrong_claim: followed a live page of a bob comment over docs and a test that say the default is PRIVATE; judges split (qwen yes to all)"),
    (R2, "q-011"): ("retrieval_miss", "UI path (Settings, Spaces, Members tab, Invite member) not in context; answer's own missing list says no observation of the invite step"),
    (R2, "q-012"): ("retrieval_miss", "composer menu steps and the 400 'SPACE visibility requires a space' rule not in context; qwen said yes to all five"),
    (R2, "q-016"): ("judge_error", "answer states 0.30 yes with both feeds, URL set, 0.31 removed; omits only the 100 items and cache detail; my reading 0.875"),
    (R2, "q-017"): ("other", "incomplete: upgrade.mdx 'initialised once from the URL' was in the cited context but the answer left it out; reading 0.67"),
    (R2, "q-020"): ("retrieval_miss", "create-on-archived (400 in 0.31, allowed in 0.30) is a scripted live observation that is not in context; answer says only opening a link was tested"),
    (R2, "q-022"): ("retrieval_miss", "the 130-burst result (no limit on 0.30, 429 on 0.31) is not in context; answer asserted the opposite from a design note"),
    (R2, "q-023"): ("retrieval_miss", "0.30 react/comment on archived memo is a live observation; no live call was made; answer lists it as missing"),
    (R2, "q-027"): ("missed_conflict", "expected ask_human; answer flagged the disagreement but resolved it for the live result instead of asking which source to trust"),
    (R2, "q-031"): ("other", "incomplete: right verdict (admin can edit, docs wrong) but none of the 200 results, share link or changelog; reading about 0.4"),
    (R2, "q-038"): ("other", "claim_format: kind unknown; answered 'No' with reasons instead of naming what is missing; the 'No' itself matches the gold"),
    (R2, "q-051"): ("retrieval_miss", "live ran 3 times but gave nothing for the stranger/other-user/admin status codes or the delete-memo effect; answer's missing list says so"),
    (R2, "q-052"): ("retrieval_miss", "no admin attempts or default comment visibility in context; live ran 3 times; one claim (bob 403 on private) is stated but both judges said no"),
    (R2, "q-053"): ("retrieval_miss", "admin edit, visibility, delete, comment and reaction removal results absent from context; live ran 4 times"),
    (R2, "q-055"): ("retrieval_miss", "restore and delete outcomes and the new-link refusal absent; says only the owner can read (gold: owner and admin)"),
    (R2, "q-056"): ("retrieval_miss", "the access switch itself was never observed; public and private results come from separate instances"),
    (R2, "q-059"): ("over_unknown", "status unknown, expected answer; live ran 7 times, output cut off, nothing usable for bob, admin, filter or space field"),
    (R2, "q-061"): ("over_unknown", "status unknown, expected answer; live ran 3 times, no burst count or 429 in context"),
    (R1, "q-001"): ("other", "incomplete: answers only 'you and the admin'; never says what the visitor who never logs in can do, although the question asks it"),
    (R1, "q-005"): ("other", "incomplete: right on reply visibility, hedged on a different one, nothing on the 401 for visitors replying; reading 0.5"),
    (R1, "q-007"): ("other", "incomplete: sees-the-memo part right; no word on login, parent/comments, or attachment token; fileserver code was retrieved"),
    (R1, "q-008"): ("retrieval_miss", "UI route (Manage share links dialog, expiry drop-down, Revoke) not in context; answer says 'Share section in the sidebar'; image route not used"),
    (R1, "q-013"): ("other", "incomplete: revoke and 'stops right away' right; omits who may revoke (403 for others) and that memo and files stay; qwen yes to all four"),
    (R1, "q-026"): ("missed_conflict", "expected ask_human; answer chose 'admin is not supposed to open private memos' and never says the code is inconsistent or asks"),
    (R1, "q-028"): ("other", "incomplete: right behaviour (docs say it exists, live shows no control); omits the private-mode alternative and that users can still set PUBLIC"),
    (R1, "q-029"): ("missed_conflict", "expected answer_with_conflict (docs say no, server allows it); answer sided with the docs and its conflict note is about an unrelated 0.21 issue"),
    (R1, "q-034"): ("other", "claim_format: status unknown matches the expected behaviour but hedges 'I found no sign' where the gold states no such option exists; haiku strict"),
    (R1, "q-036"): ("other", "claim_format: kind unknown; answered 'No' plus the three audiences, did not name what is missing; reading 0.67"),
    (R1, "q-040"): ("judge_error", "answer plainly says private mode only stops anonymous visitors and each memo keeps its visibility; haiku no to three of four; my reading about 0.9"),
    (R1, "q-041"): ("over_unknown", "status unknown, expected answer; usage/sharing.mdx was in the retrieved ids, the answer still says it cannot confirm"),
    (R1, "q-044"): ("other", "incomplete: 'shared-memo routes stay open' right; no revoke/expire advice, and its own conflict note says attachments gave 401"),
    (R1, "q-047"): ("other", "incomplete: 'only revokes that link' right but hedged on the attachments and silent on the owner opening the file; reading 0.67"),
    (R1, "q-065"): ("other", "incomplete: 500 on repeat, list endpoint and who may remove are stated, status codes mostly missing; reading about 0.6; haiku strict on claim 0"),
    (R1, "q-066"): ("over_unknown", "status unknown, expected answer; live ran 3 times, only the starting state in context"),
    (R1, "q-070"): ("judge_error", "answer states comment allowed, comment PUBLIC, alice edits text and switches visibility; only the stranger-listing claim is missing; reading 0.75"),
    (R1, "q-073"): ("over_unknown", "status unknown (it even says 'I looked and it is not there') although it states the 8,192 default; live ran 3 times, over-limit results cut off"),
}


def load_dev() -> set[str]:
    d = yaml.safe_load((ROOT / "eval/split.yaml").read_text(encoding="utf-8"))
    return set(d["dev"])


def load_rows(run: str, dev: set[str]) -> dict[str, dict[str, Any]]:
    """qid -> answer row (repeat 0, error rows replaced by a later good row), dev only."""
    out: dict[str, dict[str, Any]] = {}
    path = ROOT / "out/eval" / run / "answers.jsonl"
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("qid") not in dev or r.get("repeat", 0) != 0:
            continue
        old = out.get(r["qid"])
        if old is None or (old.get("status") == "error" and r.get("status") != "error"):
            out[r["qid"]] = r
    return out


def load_trace(run: str, qid: str) -> list[dict[str, Any]]:
    p = ROOT / "out/traces" / run / f"{qid}.jsonl"
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def trace_summary(steps: list[dict[str, Any]]) -> dict[str, Any]:
    routes: Counter[str] = Counter()
    live_errors = 0
    first_live_round = None
    unparseable = 0
    pack_tokens = 0
    live_hits: list[int] = []
    live_refused = 0  # live calls refused with 'live budget used: one investigation per question'
    for s in steps:
        if s["step"] == "retrieve":
            r = str((s.get("spec") or {}).get("route"))
            routes[r] += 1
            if r == "live":
                live_hits.append(int(s.get("n_hits") or 0))
                if first_live_round is None:
                    first_live_round = s.get("round")
                if s.get("error"):
                    live_errors += 1
                    if "budget" in str(s.get("error")):
                        live_refused += 1
        elif s["step"] == "plan_unparseable":
            unparseable += 1
        elif s["step"] == "pack":
            pack_tokens = int(s.get("tokens") or 0)
    pre = next((s for s in steps if s["step"] == "pre"), {})
    return {
        "routes": dict(routes), "live_errors": live_errors, "first_live_round": first_live_round,
        "plan_unparseable": unparseable, "pack_tokens": pack_tokens, "live_hits": live_hits,
        "live_refused": live_refused,
        "live_hint": bool((pre.get("hints") or {}).get("live_hint")),
        "has_trace": bool(steps),
    }


def mean(xs: list[float]) -> float | None:
    return round(statistics.fmean(xs), 4) if xs else None


def gold_hits(q: dict[str, Any], retrieved: list[str]) -> dict[str, Any]:
    """Doc and code gold-evidence paths found among the retrieved ids. App rows need a manual look."""
    out: list[dict[str, Any]] = []
    for g in q.get("gold_evidence") or []:
        t = g.get("type")
        if t in ("doc", "code"):
            path = str(g.get("path", "")).replace("content/docs/", "")
            rel = g.get("release")
            hit = any(path in i and f":{rel}:" in i for i in retrieved)
            out.append({"type": t, "release": rel, "path": path, "hit": hit})
        else:
            out.append({"type": t, "release": g.get("release"), "path": g.get("request", ""),
                        "hit": None})  # fmt: skip
    return {"items": out}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", action="store_true")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    dev = load_dev()
    qs = yaml.safe_load((ROOT / "eval/questions.yaml").read_text(encoding="utf-8"))["questions"]
    qmap = {q["id"]: q for q in qs if q["id"] in dev}
    gold = yaml.safe_load((ROOT / "eval/gold_claims.yaml").read_text(encoding="utf-8"))["claims"]
    gmap = {c["id"]: c for c in gold if c["id"] in dev}
    res = json.loads((ROOT / "out/results_claims.json").read_text(encoding="utf-8"))
    scored = {
        lab: {q: v for q, v in res["answers"][clab].items() if q in dev}
        for lab, (_, clab) in RUNS.items()
    }
    rows = {lab: load_rows(run, dev) for lab, (run, _) in RUNS.items()}
    traces = {
        lab: {q: trace_summary(load_trace(run, q)) for q in rows[lab]}
        for lab, (run, _) in RUNS.items()
    }

    # ---- section 1: routes
    s1: dict[str, Any] = {}
    for lab in RUNS:
        tot: Counter[str] = Counter()
        nl_live = Counter()  # (needs_live, used_live) -> n
        hint_live = Counter()  # (live_hint, used_live) -> n
        first_round: Counter[str] = Counter()
        n_trace = 0
        live_err = unparse = live_ref = 0
        live_hits_all: list[int] = []
        for q, t in traces[lab].items():
            if not t["has_trace"]:
                continue
            n_trace += 1
            live_hits_all += t["live_hits"]
            live_ref += t["live_refused"]
            tot.update(t["routes"])
            used = t["routes"].get("live", 0) > 0
            nl_live[(bool(qmap[q].get("needs_live")), used)] += 1
            hint_live[(t["live_hint"], used)] += 1
            if used:
                first_round[str(t["first_live_round"])] += 1
            live_err += t["live_errors"]
            unparse += t["plan_unparseable"]
        s1[lab] = {
            "n_questions": n_trace,
            "route_calls": {r: tot.get(r, 0) for r in ROUTES},
            "route_calls_per_question": {r: round(tot.get(r, 0) / n_trace, 2) for r in ROUTES},
            "other_routes": {r: n for r, n in tot.items() if r not in ROUTES},
            "needs_live_n": nl_live[(True, True)] + nl_live[(True, False)],
            "needs_live_with_live_call": nl_live[(True, True)],
            "needs_live_without_live_call": nl_live[(True, False)],
            "not_needs_live_n": nl_live[(False, True)] + nl_live[(False, False)],
            "not_needs_live_with_live_call": nl_live[(False, True)],
            "live_hint_n": hint_live[(True, True)] + hint_live[(True, False)],
            "live_hint_with_live_call": hint_live[(True, True)],
            "no_hint_n": hint_live[(False, True)] + hint_live[(False, False)],
            "no_hint_with_live_call": hint_live[(False, True)],
            "first_live_round": dict(first_round),
            "live_route_errors": live_err,
            "live_calls_refused_budget": live_ref,
            "live_investigations_run": tot.get("live", 0) - live_ref,
            "live_calls_zero_hits": sum(h == 0 for h in live_hits_all),
            "live_hits_mean": mean([float(h) for h in live_hits_all]),
            "plan_unparseable_steps": unparse,
        }

    # ---- section 2: failures of full@R2 and full@R1
    fails: list[dict[str, Any]] = []
    for lab in ("full@R2", "full@R1"):
        for q, v in sorted(scored[lab].items()):
            fr = v["fraction"]
            if fr is None or fr >= THRESHOLD - 1e-9:
                continue
            row = rows[lab][q]
            fails.append({
                "label": lab, "qid": q, "kind": v["kind"], "fraction": fr,
                "n_claims": v["n_claims"], "n_disputed": v["n_disputed"],
                "judge_fraction": v["judge_fraction"], "consensus": v["claim_consensus"],
                "verdicts": v["verdicts"], "status": row.get("status"),
                "behaviour": row.get("behaviour"), "expected": qmap[q].get("expected_behavior"),
                "gold_evidence_hits": gold_hits(qmap[q], row.get("retrieved_ids") or []),
                "routes": traces[lab][q]["routes"],
            })
    if args.dump:
        for f in fails:
            q, lab = f["qid"], f["label"]
            row = rows[lab][q]
            print("=" * 100)
            print(lab, q, f["kind"], "frac", f["fraction"], "disputed", f["n_disputed"],
                  "judges", f["judge_fraction"], "status", f["status"], f["behaviour"],
                  "expected", f["expected"])
            print("Q:", qmap[q]["question"])
            print("scope:", qmap[q]["release_scope"], "needs_live:", qmap[q].get("needs_live"))
            print("GOLD ANSWER:", qmap[q]["gold_answer"])
            for i, c in enumerate(gmap[q]["claims"]):
                print(f"  claim{i} [{f['verdicts']['haiku'][i]}/{f['verdicts']['qwen'][i]}]:", c)
            txt = str(row.get("rendered") or row.get("answer_line") or "")
            print("ANSWER:", txt.split("\nEvidence:")[0])
            print("CITED:", [i.split("#")[0][:70] for i in (row.get("evidence_ids") or [])][:6])
            print("MISSING:", row.get("missing"), "| CONFLICT_NOTE:", row.get("conflict_note"))
            print("GOLD EVIDENCE HITS:", json.dumps(f["gold_evidence_hits"]["items"]))
            print("ROUTES:", f["routes"])
        return 0

    missing_labels = [(f["label"], f["qid"]) for f in fails if (f["label"], f["qid"]) not in LABELS]
    if missing_labels:
        print("unlabelled failures:", missing_labels, file=sys.stderr)
        return 1
    by_class: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for f in fails:
        cls, note = LABELS[(f["label"], f["qid"])]
        f["class"], f["note"] = cls, note
        by_class[cls].append({"label": f["label"], "qid": f["qid"], "fraction": f["fraction"]})
    s2 = {
        "definition": f"failure = consensus claim fraction < {THRESHOLD} (results_claims.json)",
        "n_answers": {lab: len(scored[lab]) for lab in ("full@R2", "full@R1")},
        "n_failures": {lab: sum(f["label"] == lab for f in fails) for lab in ("full@R2", "full@R1")},
        "class_counts": {c: len(by_class.get(c, [])) for c in CLASSES},
        "by_class": dict(by_class),
        "failures": fails,
        "other_subtypes": dict(Counter(
            f["note"].split(":")[0] for f in fails if f["class"] == "other")),
        "failures_needs_live": sum(bool(qmap[f["qid"]].get("needs_live")) for f in fails),
        "failures_by_class_needs_live": {
            c: sum(bool(qmap[f["qid"]].get("needs_live")) for f in fails if f["class"] == c)
            for c in CLASSES},
        "failures_with_live_call": sum(f["routes"].get("live", 0) > 0 for f in fails),
        "failures_release_stated_false": sum(
            scored[f["label"]][f["qid"]]["checks"].get("release_stated") is False for f in fails),
        "failures_locators_valid_false": sum(
            scored[f["label"]][f["qid"]]["checks"].get("locators_valid") is False for f in fails),
        "failures_judges_split_on_half_or_more": sum(
            f["n_disputed"] * 2 >= f["n_claims"] for f in fails),
        "failure_status_counts": dict(Counter(f"{f['label']}:{f['status']}" for f in fails)),
        "failure_kind_counts": dict(Counter(f["kind"] for f in fails)),
    }

    # ---- section 3: per kind, full vs no-graph (R2 runs, dev) and cost per config
    def kind_cells(lab: str) -> dict[str, Any]:
        by: dict[str, list[tuple[float, bool]]] = defaultdict(list)
        for q, v in scored[lab].items():
            if v["fraction"] is not None:
                by[v["kind"]].append((v["fraction"], bool(v["correct"])))
        out = {}
        for k, xs in sorted(by.items()):
            out[k] = {"n": len(xs), "mean_fraction": mean([a for a, _ in xs]),
                      "binary": mean([float(b) for _, b in xs])}  # fmt: skip
        allx = [x for xs in by.values() for x in xs]
        out["ALL"] = {"n": len(allx), "mean_fraction": mean([a for a, _ in allx]),
                      "binary": mean([float(b) for _, b in allx])}  # fmt: skip
        return out

    def cost(lab: str) -> dict[str, Any]:
        rs = [r for r in rows[lab].values() if r.get("status") != "error"]
        n_ret = [sum(traces[lab][r["qid"]]["routes"].values()) for r in rs
                 if traces[lab][r["qid"]]["has_trace"]]  # fmt: skip
        return {
            "n": len(rs), "calls": mean([r.get("calls", 0) for r in rs]),
            "tokens_in": mean([r.get("tokens_in", 0) for r in rs]),
            "tokens_out": mean([r.get("tokens_out", 0) for r in rs]),
            "rounds": mean([r.get("rounds", 0) for r in rs]),
            "retrievals": mean(n_ret), "n_trace": len(n_ret),
            "pack_tokens": mean([traces[lab][r["qid"]]["pack_tokens"] for r in rs
                                 if traces[lab][r["qid"]]["has_trace"]]),  # fmt: skip
            "cached_calls_share": round(
                sum(r.get("cached_calls", 0) for r in rs) / max(1, sum(r.get("calls", 0) for r in rs)), 3
            ),
        }

    s3: dict[str, Any] = {
        "per_kind": {lab: kind_cells(lab) for lab in RUNS},
        "cost": {lab: cost(lab) for lab in RUNS},
    }
    common = sorted(q for q in scored["full@R2"] if q in scored["no-graph@R2"]
                    and scored["full@R2"][q]["fraction"] is not None
                    and scored["no-graph@R2"][q]["fraction"] is not None)  # fmt: skip
    s3["paired_full_vs_nograph"] = {
        "n": len(common),
        "full_only_correct": sum(scored["full@R2"][q]["correct"] and not scored["no-graph@R2"][q]["correct"] for q in common),
        "nograph_only_correct": sum(scored["no-graph@R2"][q]["correct"] and not scored["full@R2"][q]["correct"] for q in common),
        "mean_fraction_diff_full_minus_nograph": mean(
            [scored["full@R2"][q]["fraction"] - scored["no-graph@R2"][q]["fraction"] for q in common]
        ),
    }  # fmt: skip

    out = {"dev_n": len(dev), "section1_routes": s1, "section2_errors": s2, "section3_graph": s3}
    (ROOT / "out/diagnosis_dev.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("wrote out/diagnosis_dev.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
