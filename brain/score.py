from __future__ import annotations

import json
import statistics
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from brain import db, judge
from brain.redact import mask

OUT = db.ROOT / "out"
EVAL_DIR = db.ROOT / "eval"

# (label, run directory, release the run was made for). The ablations only ran at R2.
RUNS: list[tuple[str, str, str]] = [
    ("full@R2", "m6_r2_full", "R2"),
    ("no-graph@R2", "m6_r2_nograph", "R2"),
    ("no-live@R2", "m6_r2_nolive", "R2"),
    ("no-memory@R2", "m6_r2_nomemory", "R2"),
    ("full@R1", "m6_r1_full", "R1"),
]
COMBINED = "full R1+R2"
ABLATIONS = ["no-graph@R2", "no-live@R2", "no-memory@R2"]
MIN_ANSWERED = 0.5  # below this share of answered questions a run counts as not run
SPLIT_NOTE = (
    "The test split was launched once, errored mid-run on the usage limit, and was rerun with "
    "no agent changes in between. Dev and test questions were all run in these runs (split all). "
    "The code_sha differs between runs because it records the repo HEAD at launch; "
    "git diff 653024b..HEAD over agent, retrieve, pack, render, evalrun, score_det and llm "
    "is empty, so the answering code was identical. The full@R2 row shows run wall 0.0 s and "
    "about 10x the tokens of the other configs, which suggests its rows were carried over from "
    "an earlier pass; its per-question calls, wall and tokens are not comparable with the "
    "others (inference, not verified)."
)
RULE = (
    "Consensus rule: both judges map to the same label (correct, partial, wrong; "
    "abstained_correctly counts as correct, abstained_wrongly as wrong) -> that label; "
    "otherwise the answer is marked disputed and gets half credit. Accuracy is the mean credit "
    "(correct 1, partial 0.5, wrong 0, disputed 0.5). This is LLM consensus, not ground truth."
)


@dataclass
class RunData:
    label: str
    name: str
    release: str
    expected: list[str]
    status: str = "not run"  # ok | incomplete | not run
    reason: str = ""
    rows: dict[str, dict[str, Any]] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
    det: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def usable(self) -> bool:
        return self.status != "not run"


@dataclass
class Item:
    label: str
    qid: str
    kind: str
    split: str
    scope: str
    status: str
    verdicts: dict[str, tuple[str, str] | None]
    consensus: str

    @property
    def credit(self) -> float | None:
        return judge.CREDIT.get(self.consensus)


def load_questions() -> list[dict[str, Any]]:
    d = yaml.safe_load((EVAL_DIR / "questions.yaml").read_text(encoding="utf-8"))
    return list(d["questions"])


def load_split() -> dict[str, str]:
    d = yaml.safe_load((EVAL_DIR / "split.yaml").read_text(encoding="utf-8"))
    return {q: s for s in ("dev", "test") for q in d[s]}


def expected_for(questions: list[dict[str, Any]], release: str) -> list[str]:
    """R1-scoped questions come from the R1 run, R2 and R1->R2 ones from the R2 runs."""
    want = ("R1",) if release == "R1" else ("R2", "R1->R2")
    return [q["id"] for q in questions if q["release_scope"] in want]


def load_run(out_dir: Path, label: str, name: str, release: str, expected: list[str]) -> RunData:
    """Read one run dir. Missing, unfinished or mostly errored runs are 'not run', never filled."""
    run = RunData(label, name, release, expected)
    d = out_dir / "eval" / name
    path = d / "answers.jsonl"
    if not path.exists():
        run.reason = "no run directory or answers file"
        return run
    best: dict[str, dict[str, Any]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("qid") not in expected or r.get("repeat", 0) != 0:
            continue
        old = best.get(r["qid"])
        if old is None or (old.get("status") == "error" and r.get("status") != "error"):
            best[r["qid"]] = r
    errors = sorted(q for q, r in best.items() if r.get("status") == "error")
    ok_rows = {q: r for q, r in best.items() if r.get("status") != "error"}
    run.errors = errors
    meta_path = d / "run.json"
    if meta_path.exists():
        run.meta = json.loads(meta_path.read_text(encoding="utf-8"))
    n, total = len(ok_rows), len(expected)
    if not meta_path.exists():
        run.reason = (
            f"no run.json, the run did not finish ({n}/{total} answered, {len(errors)} errored)"
        )
        return run
    if n < MIN_ANSWERED * total:
        run.reason = f"{n}/{total} answered, {len(errors)} errored"
        return run
    run.rows = ok_rows
    run.status = "ok" if n == total else "incomplete"
    run.reason = "" if n == total else f"{n}/{total} answered, {len(errors)} errored"
    det_path = d / "det_scores.json"
    if det_path.exists():
        per = json.loads(det_path.read_text(encoding="utf-8")).get("per_question", [])
        run.det = {p["qid"]: p for p in per if "error" not in p and p["qid"] in ok_rows}
    return run


def combine(a: RunData, b: RunData, label: str) -> RunData:
    """The full agent over all 67 questions: the R1 run for R1 questions plus the R2 run."""
    c = RunData(label, f"{a.name}+{b.name}", "R1+R2", a.expected + b.expected)
    if not (a.usable and b.usable):
        c.reason = "needs both full runs: " + "; ".join(
            f"{r.label} {r.reason}" for r in (a, b) if not r.usable
        )
        return c
    c.rows = {**a.rows, **b.rows}
    c.errors = a.errors + b.errors
    c.det = {**a.det, **b.det}
    c.status = "ok" if a.status == "ok" and b.status == "ok" else "incomplete"
    c.reason = "; ".join(f"{r.label} {r.reason}" for r in (a, b) if r.reason)
    c.meta = {"code_sha": "+".join(sorted({str(r.meta.get("code_sha")) for r in (a, b)}))}
    return c


def answer_text(row: dict[str, Any]) -> str:
    return judge.clean_answer(str(row.get("rendered") or row.get("answer_line") or ""))


def run_judges(
    runs: list[RunData],
    qmap: dict[str, dict[str, Any]],
    judges: dict[str, judge.Judge],
    workers: dict[str, int] | None = None,
) -> dict[tuple[str, str], dict[str, tuple[str, str] | None]]:
    """Blind verdicts per (run label, qid) per judge. Order across runs is shuffled by qid."""
    workers = workers or {}
    by_label = {r.label: r for r in runs if r.usable}
    jobs: list[tuple[str, str]] = []
    for qid in sorted({q for r in by_label.values() for q in r.rows}):
        have = [lab for lab, r in by_label.items() if qid in r.rows]
        jobs += [(lab, qid) for lab in judge.config_order(qid, have)]
    out: dict[tuple[str, str], dict[str, tuple[str, str] | None]] = {j: {} for j in jobs}
    for jname, fn in judges.items():

        def one(job: tuple[str, str], fn: judge.Judge = fn) -> tuple[str, str] | None:
            lab, qid = job
            prompt = judge.build_prompt(qmap[qid], answer_text(by_label[lab].rows[qid]))
            return judge.judge_answer(fn, prompt)

        with ThreadPoolExecutor(max_workers=workers.get(jname, 1)) as ex:
            for job, got in zip(jobs, ex.map(one, jobs), strict=True):
                out[job][jname] = got
    return out


def build_items(
    runs: list[RunData],
    verdicts: dict[tuple[str, str], dict[str, tuple[str, str] | None]],
    qmap: dict[str, dict[str, Any]],
    splits: dict[str, str],
) -> dict[str, dict[str, Item]]:
    items: dict[str, dict[str, Item]] = {}
    for r in runs:
        items[r.label] = {}
        if not r.usable:
            continue
        for qid, row in r.rows.items():
            v = verdicts.get((r.label, qid), {})
            cons = judge.consensus((v.get("haiku") or (None,))[0], (v.get("qwen") or (None,))[0])
            items[r.label][qid] = Item(
                r.label, qid, qmap[qid]["kind"], row.get("split") or splits.get(qid, "?"),
                qmap[qid]["release_scope"], str(row.get("status")), v, cons,
            )  # fmt: skip
    return items


def combine_items(a: dict[str, Item], b: dict[str, Item], label: str) -> dict[str, Item]:
    return {q: Item(**{**i.__dict__, "label": label}) for q, i in {**a, **b}.items()}


# ---------- aggregation and formatting ----------


def accuracy(its: list[Item]) -> tuple[float | None, int]:
    """Mean consensus credit over judged items, and how many items that is."""
    cr = [i.credit for i in its if i.credit is not None]
    return (round(statistics.fmean(cr), 3) if cr else None), len(cr)


def det_mean(run: RunData, qids: list[str], key: str) -> float | None:
    v = [run.det[q][key] for q in qids if q in run.det and run.det[q].get(key) is not None]
    return round(statistics.fmean(v), 3) if v else None


def f3(x: float | None) -> str:
    return "-" if x is None else f"{x:.2f}"


def md_table(head: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(out)


def not_run_cell(r: RunData) -> str:
    return f"not run ({r.reason})"


def _subset(run: RunData, split: str | None, splits: dict[str, str]) -> list[str]:
    q = run.expected
    return [x for x in q if split is None or splits.get(x) == split]


def headline_table(
    runs: list[RunData], items: dict[str, dict[str, Item]], split: str | None,
    splits: dict[str, str],
) -> str:  # fmt: skip
    head = ["measure", *[r.label for r in runs]]
    cells: dict[str, list[str]] = {
        k: [] for k in ("expected", "answered", "errored", "acc", "dist", "beh", "beh~")
    }
    for r in runs:
        qs = _subset(r, split, splits)
        if not r.usable:
            cells["expected"].append(str(len(qs)))
            for k in list(cells)[1:]:
                cells[k].append(not_run_cell(r) if k == "answered" else "-")
            continue
        its = [items[r.label][q] for q in qs if q in items[r.label]]
        acc, n = accuracy(its)
        dist = Counter(i.consensus for i in its)
        cells["expected"].append(str(len(qs)))
        cells["answered"].append(str(len(its)))
        cells["errored"].append(str(sum(q in r.errors for q in qs)))
        cells["acc"].append(f"{f3(acc)} (n={n})")
        cells["dist"].append(
            "/".join(str(dist.get(k, 0)) for k in ("correct", "partial", "wrong", "disputed"))
        )
        cells["beh"].append(f3(det_mean(r, qs, "behaviour_exact")))
        cells["beh~"].append(f3(det_mean(r, qs, "behaviour_loose")))
    names = {
        "expected": "questions in scope", "answered": "n answered", "errored": "errored",
        "acc": "accuracy, judge consensus",
        "dist": "correct/partial/wrong/disputed", "beh": "behaviour_exact (deterministic)",
        "beh~": "behaviour_loose (deterministic)",
    }  # fmt: skip
    return md_table(head, [[names[k], *v] for k, v in cells.items()])


def kind_table(runs: list[RunData], items: dict[str, dict[str, Item]], kinds: list[str]) -> str:
    rows = []
    for k in kinds:
        row = [k]
        for r in runs:
            if not r.usable:
                row.append("not run")
                continue
            its = [i for i in items[r.label].values() if i.kind == k]
            qs = [i.qid for i in its]
            acc, _n = accuracy(its)
            row.append(f"{f3(acc)} / beh {f3(det_mean(r, qs, 'behaviour_exact'))} (n={len(its)})")
        rows.append(row)
    return md_table(["kind", *[r.label for r in runs]], rows)


def det_table(runs: list[RunData], split: str | None, splits: dict[str, str]) -> str:
    keys = ["ids_exist", "release_ok", "stale_free", "behaviour_exact", "behaviour_loose",
            "recall_cited"]  # fmt: skip
    rows = []
    for k in keys:
        row = [k]
        for r in runs:
            row.append(f3(det_mean(r, _subset(r, split, splits), k)) if r.usable else "not run")
        rows.append(row)
    return md_table(["deterministic metric", *[r.label for r in runs]], rows)


def leak_classes(
    leak: dict[str, dict[str, Any]], qmap: dict[str, dict[str, Any]]
) -> dict[str, str]:
    """qid -> 'A' or 'PN' for the live questions in the leak check (reader verdict)."""
    return {
        q: ("A" if v["reader"] == "A" else "PN")
        for q, v in leak.items()
        if q in qmap and qmap[q]["kind"] == "live"
    }


def leak_table(runs: list[RunData], items: dict[str, dict[str, Item]], cls: dict[str, str]) -> str:
    rows = []
    for name, want in (("reader A (answerable from stored rows)", "A"),
                       ("reader P or N (partial or not in the brain)", "PN")):  # fmt: skip
        row = [name]
        for r in runs:
            if not r.usable:
                row.append("not run")
                continue
            its = [i for q, i in items[r.label].items() if cls.get(q) == want]
            acc, n = accuracy(its)
            row.append(f"{f3(acc)} (n={n})")
        rows.append(row)
    return md_table(["live questions by leak class", *[r.label for r in runs]], rows)


def _routes(trace: Path) -> Counter[str]:
    c: Counter[str] = Counter()
    if trace.exists():
        for line in trace.read_text(encoding="utf-8").splitlines():
            s = json.loads(line)
            if s.get("step") == "retrieve":
                c[str((s.get("spec") or {}).get("route"))] += 1
    return c


def cause(out_dir: Path, full: RunData, abl: RunData, qid: str) -> str:
    """One line from the traces: what the ablated run did differently from the full one."""
    fr, ar = full.rows[qid], abl.rows[qid]
    rf = _routes(out_dir / "traces" / full.name / f"{qid}.jsonl")
    ra = _routes(out_dir / "traces" / abl.name / f"{qid}.jsonl")
    parts = [(f"full {fr.get('status')}/{fr.get('behaviour')}, ablated "
             f"{ar.get('status')}/{ar.get('behaviour')}")]  # fmt: skip
    if rf or ra:
        lost = sorted(set(rf) - set(ra))
        parts.append("routes used only by full: " + (", ".join(lost) if lost else "none")
                     + f"; retrievals {sum(rf.values())} vs {sum(ra.values())}")  # fmt: skip
    else:
        parts.append("no trace file")
    miss = ar.get("missing") or []
    if miss:
        parts.append("ablated answer lacks: " + mask(str(miss[0]))[:110])
    return "; ".join(parts)


def ablation_section(
    out_dir: Path, runs: dict[str, RunData], items: dict[str, dict[str, Item]]
) -> str:
    full = runs["full@R2"]
    out: list[str] = []
    for name in ABLATIONS:
        a = runs[name]
        out.append(f"### {name} vs full@R2")
        if not (full.usable and a.usable):
            out.append(f"Not run or not comparable: full@R2 {full.reason or full.status}; "
                       f"{name} {a.reason or a.status}.\n")  # fmt: skip
            continue
        common = sorted(
            q for q in items[name]
            if q in items["full@R2"]
            and items[name][q].consensus != "unjudged"
            and items["full@R2"][q].consensus != "unjudged"
        )  # fmt: skip
        lab = {q: (items["full@R2"][q].consensus, items[name][q].consensus) for q in common}
        changed = {q: v for q, v in lab.items() if v[0] != v[1]}
        if not changed:
            out.append(f"This ablation changed nothing: identical consensus on all "
                       f"{len(common)} common questions.\n")  # fmt: skip
            continue
        for title, pair in (("correct -> wrong", ("correct", "wrong")),
                            ("wrong -> correct", ("wrong", "correct"))):  # fmt: skip
            qs = [q for q, v in changed.items() if v == pair]
            out.append(f"{title} ({len(qs)}):")
            out += [f"- {q}: {cause(out_dir, full, a, q)}" for q in qs] or ["- none"]
        other = [f"{q} ({v[0]} -> {v[1]})" for q, v in changed.items()
                 if v not in (("correct", "wrong"), ("wrong", "correct"))]  # fmt: skip
        out.append(f"other changes involving partial or disputed ({len(other)}): "
                   + (", ".join(other) or "none"))  # fmt: skip
        out.append(f"common questions: {len(common)}, changed: {len(changed)}\n")
    return "\n".join(out)


def cost_table(runs: list[RunData]) -> str:
    rows = []
    for r in runs:
        if not r.usable:
            rows.append([r.label, not_run_cell(r), "-", "-", "-", "-"])
            continue
        rs = list(r.rows.values())
        rows.append([
            r.label, str(len(rs)),
            f"{statistics.fmean(x.get('calls', 0) for x in rs):.2f}",
            f"{statistics.fmean(x.get('wall_s', 0.0) for x in rs):.1f}",
            f"{statistics.fmean(x.get('tokens_in', 0) for x in rs):.0f}",
            str(r.meta.get("wall_s", "-")),
        ])  # fmt: skip
    return md_table(["config", "n answered", "model calls / question", "wall s / question",
                     "tokens in / question", "run wall s"], rows)  # fmt: skip


def judge_stats(items: dict[str, dict[str, Item]]) -> dict[str, Any]:
    pairs, raw = [], 0
    dist: dict[str, Counter[str]] = {"haiku": Counter(), "qwen": Counter()}
    total = unj = 0
    for per in items.values():
        for i in per.values():
            total += 1
            h = (i.verdicts.get("haiku") or (None,))[0]
            q = (i.verdicts.get("qwen") or (None,))[0]
            dist["haiku"][h or "none"] += 1
            dist["qwen"][q or "none"] += 1
            if h and q:
                pairs.append((judge.collapse(h), judge.collapse(q)))
                raw += judge.collapse(h) == judge.collapse(q)
            else:
                unj += 1
    return {"n_pairs": len(pairs), "kappa": judge.cohen_kappa(pairs),  # type: ignore[arg-type]
            "raw": round(raw / len(pairs), 3) if pairs else None,
            "dist": dist, "unjudged": unj, "total": total}  # fmt: skip


def calibration_section(cal: dict[str, list[dict[str, Any]]]) -> str:
    names = list(cal)
    n = len(next(iter(cal.values()))) if cal else 0
    rows = []
    for k in range(n):
        base = cal[names[0]][k]
        row = [base["qid"], base["expected"]]
        for nm in names:
            c = cal[nm][k]
            row.append(f"{c['verdict']} ({'agree' if c['agrees'] else 'DISAGREE'})")
        rows.append(row)
    out = [md_table(["item", "stored label", *names], rows), ""]
    for nm in names:
        ok = sum(c["agrees"] for c in cal[nm])
        flag = "  Disagrees with more than 1 of 5 stored labels; labels not changed." if (
            n - ok > 1) else ""  # fmt: skip
        out.append(f"- {nm}: agrees with {ok}/{n} stored labels.{flag}")
    out.append("Agreement rule: a partial or wrong verdict counts as 'incorrect', correct as "
               "'correct'.")  # fmt: skip
    return "\n".join(out)


def render_results(
    out_dir: Path, runs: list[RunData], comb: RunData, items: dict[str, dict[str, Item]],
    cal: dict[str, list[dict[str, Any]]], qs: list[dict[str, Any]], splits: dict[str, str],
    leak: dict[str, dict[str, Any]],
) -> str:  # fmt: skip
    qmap = {q["id"]: q for q in qs}
    cols = [*runs, comb]
    kinds = sorted({q["kind"] for q in qs})
    ntest = sum(s == "test" for s in splits.values())
    st = judge_stats({k: v for k, v in items.items() if k != COMBINED})
    by = {r.label: r for r in runs}
    src = "measured; answers out/eval/<run>/answers.jsonl, judgments out/judge_log.jsonl"
    L: list[str] = [
        "# Evaluation results, LLM-consensus grading",
        "",
        "Grades are LLM consensus of two blind judges, not ground truth. " + RULE,
        "",
        "## Headline",
        "",
        f"### Test split ({ntest} questions)",
        "",
        headline_table(cols, items, "test", splits),
        "",
        (
            f"Source: {src}; deterministic columns from out/eval/<run>/det_scores.json. The "
            f"ablation and R2 runs cover the {len(runs[0].expected)} R2-scoped questions only, so "
            "their test counts are smaller; 'full R1+R2' joins the R1 run (R1 questions) with the "
            "R2 run."
        ),
        "",
        f"### All {len(qs)} questions",
        "",
        headline_table(cols, items, None, splits),
        "",
        f"Source: {src}.",
        "",
        "## Per kind (all questions)",
        "",
        kind_table(cols, items, kinds),
        "",
        (f"Cells: consensus accuracy / deterministic behaviour_exact (n judged). Source: {src}."),
        "",
        "## Deterministic checks",
        "",
        "All questions:",
        "",
        det_table(cols, None, splits),
        "",
        "Test split:",
        "",
        det_table(cols, "test", splits),
        "",
        (
            "recall_cited averages over questions with resolvable gold locators only. Source: "
            "measured; out/eval/<run>/det_scores.json (brain.score_det)."
        ),
        "",
        "## Live questions by leak class",
        "",
        leak_table(cols, items, leak_classes(leak, qmap)),
        "",
        (
            "Class from eval/leak_check.yaml reader verdict: A against P and N together. "
            f"Source: {src}."
        ),
        "",
        "## What broke per ablation",
        "",
        ablation_section(out_dir, by, items),
        (
            "Flips use consensus labels on questions both runs answered and both judges graded. "
            "Causes come from out/traces/<run>/<qid>.jsonl."
        ),
        "",
        "## Calls and wall time",
        "",
        cost_table(runs),
        "",
        (
            "Note: run wall 0.0 s and the token count for full@R2 reflect rows carried over "
            "from a pass made before the llm.py token fix, so calls, wall and tokens for that "
            "row are not comparable with the other configs; accuracy columns are unaffected."
        ),
        "",
        (
            "Source: measured; out/eval/<run>/answers.jsonl and run.json. The answering runs share "
            "a machine with other jobs, so wall times are indicative."
        ),
        "",
        "## Judges",
        "",
        (
            f"Judges: haiku (claude cli) and local {judge.llm.OLLAMA_MODEL} (temperature 0, seed 42). "
            "Each sees the question, the gold answer text, the expected behaviour and the final "
            "answer text only; no run name, citations or trace; judging order across configs is "
            "shuffled by qid hash."
        ),
        "",
        (
            f"- Cohen's kappa (correct/partial/wrong): {st['kappa']} over {st['n_pairs']} answers "
            f"both judged; raw agreement {st['raw']}. Unjudged (a judge gave no usable verdict): "
            f"{st['unjudged']} of {st['total']}."
        ),
        f"- haiku verdicts: {dict(st['dist']['haiku'])}",
        f"- qwen verdicts: {dict(st['dist']['qwen'])}",
        "- Source: measured; out/judge_log.jsonl.",
        "",
        "### Calibration (eval/calibration.yaml, 5 items)",
        "",
        calibration_section(cal),
        "",
        "## Run metadata",
        "",
        md_table(
            ["config", "run", "status", "code_sha", "repeats", "release"],
            [
                [
                    r.label,
                    r.name,
                    r.status + (f" ({r.reason})" if r.reason else ""),
                    str(r.meta.get("code_sha", "-")),
                    str(r.meta.get("repeats", "-")),
                    r.release,
                ]
                for r in runs
            ],
        ),
        "",
        "repeats=1 for every run, so the numbers carry no run-to-run variance estimate and "
        "differences of one or two questions are within noise. " + SPLIT_NOTE,
        "",
        f"Generated {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())} by `brain score`.",
        "",
    ]
    return "\n".join(L)


def default_writers() -> list[Callable[..., None]]:
    from brain import answers_md

    return [answers_md.write_all]


def write_judge_log(path: Path, verdicts: dict[tuple[str, str], dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for (lab, qid), per in sorted(verdicts.items()):
            for jn, got in per.items():
                f.write(json.dumps({"config": lab, "qid": qid, "judge": jn,
                                    "verdict": got[0] if got else None,
                                    "reason": mask(got[1]) if got else ""}) + "\n")  # fmt: skip


def run_calibration(
    judges: dict[str, judge.Judge], qmap: dict[str, dict[str, Any]], path: Path
) -> dict[str, list[dict[str, Any]]]:
    items = yaml.safe_load(path.read_text(encoding="utf-8"))["items"]
    return {n: judge.calibrate(fn, items, qmap) for n, fn in judges.items()}


def score_all(
    out_dir: Path = OUT,
    judges: dict[str, judge.Judge] | None = None,
    questions: list[dict[str, Any]] | None = None,
    splits: dict[str, str] | None = None,
    leak: dict[str, dict[str, Any]] | None = None,
    calibration: Path | None = None,
    workers: dict[str, int] | None = None,
    writers: list[Callable[..., None]] | None = None,
) -> Path:
    """Load the runs, judge them blind, write results.md (and the answer pages via writers)."""
    judges = judges or judge.JUDGES
    qs = questions or load_questions()
    splits = splits or load_split()
    qmap = {q["id"]: q for q in qs}
    if leak is None:
        leak = yaml.safe_load((EVAL_DIR / "leak_check.yaml").read_text(encoding="utf-8"))[
            "live_questions"
        ]
    runs = [load_run(out_dir, lab, nm, rel, expected_for(qs, rel)) for lab, nm, rel in RUNS]
    by = {r.label: r for r in runs}
    comb = combine(by["full@R2"], by["full@R1"], COMBINED)
    cal = run_calibration(judges, qmap, calibration or EVAL_DIR / "calibration.yaml")
    verdicts = run_judges(runs, qmap, judges, workers or {"haiku": 3, "qwen": 1})
    items = build_items(runs, verdicts, qmap, splits)
    items[COMBINED] = (
        combine_items(items["full@R1"], items["full@R2"], COMBINED) if comb.usable else {}
    )
    write_judge_log(out_dir / "judge_log.jsonl", verdicts)
    text = render_results(out_dir, runs, comb, items, cal, qs, splits, leak)
    dest = out_dir / "results.md"
    dest.write_text(text, encoding="utf-8")
    for w in writers or []:
        w(out_dir, by, items, qmap)
    return dest
