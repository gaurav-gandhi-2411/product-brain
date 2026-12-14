"""Claim-level scoring of the eval answers (method v2).

v1 (brain.score) asked two judges for one verdict per answer against the whole gold answer. The
judges agreed on 0.549 of answers (kappa 0.314), so v2 splits the gold answer into atomic
claims (eval/gold_claims.yaml, frozen, sha256 in eval/FROZEN_CLAIMS) and asks a yes/no question
per claim.

Frozen file. The sha256 of gold_claims.yaml is taken over the bytes with CRLF turned into LF,
as eval/FROZEN.md describes for the other frozen files. A mismatch stops the run before any
answer is read.

Judges. haiku (claude cli, cached) and the local qwen2.5:7b (cached) each see only the
question, ONE claim and the answer text from judge.clean_answer (no evidence list, no ids, no
confidence). They never see the other judge's verdict, the config name or the gold answer.
The order of configs is shuffled per question with judge.config_order.

Scores.
- per judge, answer score = share of its judged claims it marked present
- consensus per claim: both yes 1.0, both no 0.0, they disagree 0.5 (labelled disputed);
  a claim one judge failed to answer is unjudged and left out of the share
- answer consensus fraction = mean of the claim consensus values
- an answer counts as CORRECT (binary) when its consensus fraction is >= 0.7 (THRESHOLD). The
  threshold was fixed before any v2 result was looked at. The same rule is applied to each judge
  alone for the answer-level kappa. Accuracy is also reported as the mean claim fraction.

Deterministic checks, reported apart from the judge scores. They read the answer text only and
are plain rules, not tuned against system answers.
- unknown_stated (kind unknown): text matches a refusal or absence phrase (UNKNOWN_RE).
- missing_named (kind unknown): at least 40% of the content words of one gold missing-thing
  (questions.yaml `missing`) appear in the answer. Words match when equal or when both have 5+
  letters and share the first five.
- both_values (kind change): the answer names both 0.30 and 0.31, and for each release side
  (gold claims that name only that release) some claim shares at least 40% of its content words
  with the answer.
- conflict_flagged (kind conflict): the answer has a conflict marker (a "Conflict:" line from
  the renderer, or a word like conflict, disagree, contradict, inconsistent, mismatch).
- release_stated (any kind): applies when the question names a release (0.30 or 0.31); passes
  when the answer names every release the question names.
- locators_valid (all kinds): the cited ids exist and belong to the release scope, from the
  run's det_scores.json (brain.score_det ids_exist and release_ok).

Statistics. Bootstrap 95% CI: 2000 resamples of questions, seed 42, percentile method. Paired
McNemar: exact two-sided binomial on the discordant pairs of the binary correct label over the
question ids both configs answered.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import re
import statistics
import sys
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import yaml

from brain import judge, llm, runnotes, score

CLAIMS_PATH = score.EVAL_DIR / "gold_claims.yaml"
HASH_PATH = score.EVAL_DIR / "FROZEN_CLAIMS"
THRESHOLD = 0.7
BOOT_N = 2000
BOOT_SEED = 42
V1_KAPPA = 0.314
V1_RAW = 0.549
OVERLAP_MIN = 0.4
JUDGE_NAMES = ("haiku", "qwen")

SYSTEM = judge.SYSTEM
UNKNOWN_RE = re.compile(
    r"\b(?:don't know|do not know|cannot (?:say|determine|tell|find)|can't (?:say|determine|tell)"
    r"|not determinable|no way to|nothing (?:in|shows|found|records)|no (?:such|built-in|"
    r"documented|evidence)|not (?:found|documented|available|possible|supported)|"
    r"(?:does not|doesn't) (?:exist|have|record|support)|there is no|there's no|could not find|"
    r"couldn't find|found nothing|unable to)\b",
    re.IGNORECASE,
)
CONFLICT_RE = re.compile(
    r"\b(?:conflicts?|conflicting|disagree\w*|contradict\w*|inconsistent|inconsistency|mismatch)\b",
    re.IGNORECASE,
)
_VERSION = re.compile(r"\b0\.3[01]\b")
_STOP = frozenset(
    [
        "the",
        "and",
        "for",
        "that",
        "this",
        "with",
        "from",
        "not",
        "but",
        "are",
        "was",
        "were",
        "has",
        "have",
        "had",
        "can",
        "could",
        "would",
        "will",
        "its",
        "into",
        "than",
        "then",
        "they",
        "them",
        "their",
        "there",
        "here",
        "what",
        "when",
        "which",
        "who",
        "how",
        "any",
        "all",
        "one",
        "only",
        "also",
        "more",
        "most",
        "such",
        "each",
        "both",
        "does",
        "did",
        "out",
        "per",
        "via",
        "too",
        "you",
        "your",
        "our",
    ]
)
_TOKEN = re.compile(r"[a-z0-9]+")


class ClaimsFrozenError(RuntimeError):
    """The claims file no longer matches the hash recorded in eval/FROZEN_CLAIMS."""


# ---------- frozen file ----------


def frozen_hash(path: Path) -> str:
    """sha256 over the file bytes with CRLF normalised to LF."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def verify_frozen(path: Path = CLAIMS_PATH, hash_path: Path = HASH_PATH) -> str:
    """Return the hash when it matches the recorded one, raise ClaimsFrozenError otherwise."""
    want = hash_path.read_text(encoding="utf-8").split()[0]
    got = frozen_hash(path)
    if got != want:
        raise ClaimsFrozenError(
            f"{path.name} hash {got} does not match {hash_path.name} {want}; refusing to score"
        )
    return got


def load_claims(path: Path = CLAIMS_PATH) -> dict[str, dict[str, Any]]:
    """qid -> {'kind': ..., 'claims': [text, ...]}."""
    d = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {c["id"]: {"kind": c["kind"], "claims": list(c["claims"])} for c in d["claims"]}


# ---------- deterministic checks ----------


def tokens(text: str) -> list[str]:
    """Lowercase content words: 3+ characters, no stopwords."""
    return [t for t in _TOKEN.findall(text.lower()) if len(t) >= 3 and t not in _STOP]


def _match(a: str, b: str) -> bool:
    return a == b or (len(a) >= 5 and len(b) >= 5 and a[:5] == b[:5])


def overlap(term: str, answer: str) -> float:
    """Share of the content words of `term` found in `answer` (0.0 when term has none)."""
    want = set(tokens(term))
    if not want:
        return 0.0
    have = set(tokens(answer))
    return sum(any(_match(w, h) for h in have) for w in want) / len(want)


def check_unknown(answer: str, missing: list[str]) -> dict[str, bool]:
    return {
        "unknown_stated": bool(UNKNOWN_RE.search(answer)),
        "missing_named": any(overlap(m, answer) >= OVERLAP_MIN for m in missing),
    }


def check_change(answer: str, claims: list[str]) -> dict[str, bool]:
    both = "0.30" in answer and "0.31" in answer
    r1 = [c for c in claims if "0.30" in c and "0.31" not in c]
    r2 = [c for c in claims if "0.31" in c and "0.30" not in c]
    sides = all(any(overlap(c, answer) >= OVERLAP_MIN for c in side) for side in (r1, r2) if side)
    return {"both_values": both and sides}


def check_conflict(answer: str) -> dict[str, bool]:
    return {"conflict_flagged": bool(CONFLICT_RE.search(answer))}


def check_release(question: str, answer: str) -> dict[str, bool]:
    named = set(_VERSION.findall(question))
    if not named:
        return {}
    return {"release_stated": all(v in answer for v in named)}


def det_checks(
    q: dict[str, Any], kind: str, claims: list[str], answer: str, det: dict[str, Any] | None
) -> dict[str, bool | None]:
    """All applicable deterministic checks for one answer. Inapplicable ones are absent."""
    out: dict[str, bool | None] = {}
    if kind == "unknown":
        out.update(check_unknown(answer, [str(m) for m in q.get("missing") or []]))
    if kind == "change":
        out.update(check_change(answer, claims))
    if kind == "conflict":
        out.update(check_conflict(answer))
    out.update(check_release(str(q.get("question", "")), answer))
    if det is None:
        out["locators_valid"] = None
    else:
        out["locators_valid"] = bool(det.get("ids_exist") == 1.0 and det.get("release_ok") == 1.0)
    return out


# ---------- claim judging ----------


def build_claim_prompt(question: str, claim: str, answer: str) -> str:
    """The blind prompt: question, one claim, answer. Nothing else."""
    return (
        "Check one claim against an answer to a question about a software product.\n\n"
        f"Question: {question}\n\n"
        f"Claim: {claim}\n\n"
        f"Answer:\n<<<\n{answer}\n>>>\n\n"
        "Say yes only if the answer states this claim, in any wording, and does not contradict "
        "it. Say no if the answer leaves it out, only hints at it, or says something different. "
        "Judge only what the answer says. Do not reward length or hedging.\n\n"
        'Reply with only this JSON: {"present": "yes" or "no", "reason": "<one short line>"}'
    )


def parse_present(text: str) -> str | None:
    """'yes' or 'no' from a JSON reply (a code fence is tolerated), else None."""
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(d, dict):
        return None
    v = str(d.get("present", "")).strip().lower()
    return v if v in ("yes", "no") else None


def judge_claim(fn: judge.Judge, prompt: str) -> str | None:
    """One retry with a reminder (a changed prompt). A usage limit is not swallowed."""
    for extra in ("", "\n\nYour last reply was not valid. Reply with the JSON object only."):
        try:
            got = parse_present(fn(prompt + extra))
        except llm.UsageLimit:
            raise
        except llm.LLMError:
            got = None
        if got:
            return got
    return None


Verdicts = dict[tuple[str, str], dict[str, list[str | None]]]


def run_claim_judges(
    runs: list[score.RunData],
    qmap: dict[str, dict[str, Any]],
    claims: dict[str, dict[str, Any]],
    judges: dict[str, judge.Judge],
    workers: dict[str, int] | None = None,
    log: Callable[[str], None] | None = None,
    skip: dict[str, set[tuple[str, str, int]]] | None = None,
) -> Verdicts:
    """(label, qid) -> judge -> one 'yes'/'no'/None per gold claim, in claim order.

    The judges run at the same time, each with its own pool; qwen defaults to one worker. skip
    maps a judge to (label, qid, claim index) keys it is not asked about (they stay None).
    """
    skip = skip or {}
    workers = workers or {"haiku": 3, "qwen": 1}
    by_label = {r.label: r for r in runs if r.usable}
    keys: list[tuple[str, str]] = []
    for qid in sorted({q for r in by_label.values() for q in r.rows}):
        if qid not in claims:
            continue
        have = [lab for lab, r in by_label.items() if qid in r.rows]
        keys += [(lab, qid) for lab in judge.config_order(qid, have)]
    jobs = [(k, i) for k in keys for i in range(len(claims[k[1]]["claims"]))]
    out: Verdicts = {k: {j: [None] * len(claims[k[1]]["claims"]) for j in judges} for k in keys}

    def run_one(jname: str, fn: judge.Judge) -> None:
        def one(job: tuple[tuple[str, str], int]) -> str | None:
            (lab, qid), i = job
            if (lab, qid, i) in skip.get(jname, ()):
                return None
            prompt = build_claim_prompt(
                qmap[qid]["question"],
                claims[qid]["claims"][i],
                score.answer_text(by_label[lab].rows[qid]),
            )
            return judge_claim(fn, prompt)

        with ThreadPoolExecutor(max_workers=workers.get(jname, 1)) as ex:
            for n, (job, got) in enumerate(zip(jobs, ex.map(one, jobs), strict=True), 1):
                out[job[0]][jname][job[1]] = got
                if log and n % 100 == 0:
                    log(f"{jname}: {n}/{len(jobs)} claims judged")

    with ThreadPoolExecutor(max_workers=len(judges)) as ex:
        futs = [ex.submit(run_one, n, f) for n, f in judges.items()]
        for f in futs:
            f.result()
    return out


# ---------- aggregation ----------


def claim_consensus(h: str | None, q: str | None) -> float | None:
    """1.0 both yes, 0.0 both no, 0.5 when they disagree, None when either gave no verdict."""
    if h is None or q is None:
        return None
    if h == q:
        return 1.0 if h == "yes" else 0.0
    return 0.5


def mean_or_none(xs: list[float]) -> float | None:
    return statistics.fmean(xs) if xs else None


def judge_fraction(vs: list[str | None]) -> float | None:
    got = [v == "yes" for v in vs if v is not None]
    return sum(got) / len(got) if got else None


def is_correct(fraction: float | None) -> bool | None:
    """Binary label: consensus fraction >= THRESHOLD (small epsilon for float sums)."""
    return None if fraction is None else fraction >= THRESHOLD - 1e-9


def answer_result(per: dict[str, list[str | None]]) -> dict[str, Any]:
    """Scores for one answer from its per-judge claim verdicts."""
    cons = [claim_consensus(h, q) for h, q in zip(per["haiku"], per["qwen"], strict=True)]
    frac = mean_or_none([c for c in cons if c is not None])
    fj = {j: judge_fraction(per[j]) for j in per}
    return {
        "n_claims": len(cons), "n_judged": sum(c is not None for c in cons),
        "n_disputed": sum(c == 0.5 for c in cons), "consensus": cons, "fraction": frac,
        "correct": is_correct(frac), "judge_fraction": fj,
        "judge_correct": {j: is_correct(v) for j, v in fj.items()},
        "verdicts": per,
    }  # fmt: skip


def cohen_kappa_binary(pairs: list[tuple[bool, bool]]) -> float | None:
    """Cohen's kappa for two raters on a binary label; None when undefined."""
    return judge.cohen_kappa([(str(a), str(b)) for a, b in pairs])  # type: ignore[arg-type]


def raw_agreement(pairs: list[tuple[Any, Any]]) -> float | None:
    return sum(a == b for a, b in pairs) / len(pairs) if pairs else None


def agreement(results: dict[str, dict[str, dict[str, Any]]]) -> dict[str, Any]:
    """Claim-level and answer-level kappa between haiku and qwen over every scored answer."""
    cp: list[tuple[bool, bool]] = []
    ap: list[tuple[bool, bool]] = []
    for per in results.values():
        for r in per.values():
            for h, q in zip(r["verdicts"]["haiku"], r["verdicts"]["qwen"], strict=True):
                if h is not None and q is not None:
                    cp.append((h == "yes", q == "yes"))
            hc, qc = r["judge_correct"]["haiku"], r["judge_correct"]["qwen"]
            if hc is not None and qc is not None:
                ap.append((hc, qc))
    return {
        "claim_pairs": len(cp), "claim_kappa": cohen_kappa_binary(cp),
        "claim_raw": raw_agreement(cp), "answer_pairs": len(ap),
        "answer_kappa": cohen_kappa_binary(ap), "answer_raw": raw_agreement(ap),
        "claim_yes": {"haiku": sum(a for a, _ in cp), "qwen": sum(b for _, b in cp)},
    }  # fmt: skip


def bootstrap_ci(
    values: list[float], n: int = BOOT_N, seed: int = BOOT_SEED
) -> tuple[float, float] | None:
    """Percentile 95% CI of the mean, resampling the list (questions) with replacement."""
    if not values:
        return None
    rng = random.Random(seed)
    k = len(values)
    means = sorted(sum(values[rng.randrange(k)] for _ in range(k)) / k for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact binomial p on the discordant counts (b one way, c the other)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2 * tail)


def paired(base: dict[str, dict[str, Any]], other: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Counts of paired binary outcomes on the question ids both configs have a label for."""
    common = sorted(
        q for q in base if q in other and base[q]["correct"] is not None
        and other[q]["correct"] is not None
    )  # fmt: skip
    both = sum(base[q]["correct"] and other[q]["correct"] for q in common)
    neither = sum(not base[q]["correct"] and not other[q]["correct"] for q in common)
    b = sum(base[q]["correct"] and not other[q]["correct"] for q in common)
    c = sum(not base[q]["correct"] and other[q]["correct"] for q in common)
    return {"n": len(common), "both_correct": both, "both_wrong": neither,
            "full_only": b, "ablated_only": c, "p": mcnemar_exact(b, c),
            "flipped_down": [q for q in common if base[q]["correct"] and not other[q]["correct"]],
            "flipped_up": [q for q in common if not base[q]["correct"] and other[q]["correct"]]}  # fmt: skip


def summarise(
    res: dict[str, dict[str, Any]],
    kinds: dict[str, str],
    splits: dict[str, str],
    subset: Callable[[str], bool] = lambda q: True,
) -> dict[str, Any]:
    qs = [q for q in sorted(res) if subset(q) and res[q]["correct"] is not None]
    binv = [float(res[q]["correct"]) for q in qs]
    frac = [float(res[q]["fraction"]) for q in qs]
    return {
        "n": len(qs),
        "acc_binary": mean_or_none(binv), "acc_binary_ci": bootstrap_ci(binv),
        "acc_fraction": mean_or_none(frac), "acc_fraction_ci": bootstrap_ci(frac),
    }  # fmt: skip


def config_summary(
    res: dict[str, dict[str, Any]], kinds: dict[str, str], splits: dict[str, str]
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "all": summarise(res, kinds, splits),
        "test": summarise(res, kinds, splits, lambda q: splits.get(q) == "test"),
        "dev": summarise(res, kinds, splits, lambda q: splits.get(q) == "dev"),
    }
    out["by_kind"] = {
        k: summarise(res, kinds, splits, lambda q, k=k: kinds[q] == k)
        for k in sorted({kinds[q] for q in res})
    }
    return out


def det_rates(
    dets: dict[str, dict[str, bool | None]], kinds: dict[str, str]
) -> dict[str, dict[str, Any]]:
    """check name -> {'n', 'pass', 'rate', 'by_kind': {kind: (pass, n)}} over applicable answers."""
    out: dict[str, dict[str, Any]] = {}
    for qid, checks in dets.items():
        for name, ok in checks.items():
            if ok is None:
                continue
            d = out.setdefault(name, {"n": 0, "pass": 0, "by_kind": {}})
            d["n"] += 1
            d["pass"] += int(ok)
            bk = d["by_kind"].setdefault(kinds[qid], [0, 0])
            bk[0] += int(ok)
            bk[1] += 1
    for d in out.values():
        d["rate"] = d["pass"] / d["n"] if d["n"] else None
    return out


# ---------- the whole run ----------


def _fmt(x: float | None) -> str:
    return "-" if x is None else f"{x:.2f}"


def _ci(v: float | None, ci: tuple[float, float] | None) -> str:
    return "-" if v is None or ci is None else f"{v:.2f} [{ci[0]:.2f}, {ci[1]:.2f}]"


def rescore(
    run_specs: list[tuple[str, str, str]],
    baseline: str,
    out_dir: Path = score.OUT,
    judges: dict[str, judge.Judge] | None = None,
    claims_path: Path = CLAIMS_PATH,
    hash_path: Path = HASH_PATH,
    combine_label: str | None = None,
    combine_parts: list[str] | None = None,
    workers: dict[str, int] | None = None,
    stem: str = "results_claims",
    log: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Score every run at claim level; write <stem>.md and <stem>.json under out_dir."""
    sha = verify_frozen(claims_path, hash_path)  # refuses before any answer is read
    t0 = time.time()
    calls_before = _log_len()
    judges = judges or judge.JUDGES
    qs = score.load_questions()
    qmap = {q["id"]: q for q in qs}
    splits = score.load_split()
    claims = load_claims(claims_path)
    kinds = {q: claims[q]["kind"] for q in claims}
    runs = [score.load_run(out_dir, lab, nm, rel, score.expected_for(qs, rel))
            for lab, nm, rel in run_specs]  # fmt: skip
    verdicts = run_claim_judges(runs, qmap, claims, judges, workers, log)
    results: dict[str, dict[str, dict[str, Any]]] = {}
    dets: dict[str, dict[str, dict[str, bool | None]]] = {}
    for r in runs:
        results[r.label], dets[r.label] = {}, {}
        for qid in r.rows if r.usable else []:
            if qid not in claims:
                continue
            results[r.label][qid] = answer_result(verdicts[(r.label, qid)])
            dets[r.label][qid] = det_checks(
                qmap[qid],
                kinds[qid],
                claims[qid]["claims"],
                score.answer_text(r.rows[qid]),
                r.det.get(qid),
            )
    if combine_label and combine_parts:
        parts = [p for p in combine_parts if p in results]
        results[combine_label] = {q: v for p in parts for q, v in results[p].items()}
        dets[combine_label] = {q: v for p in parts for q, v in dets[p].items()}
    summaries = {lab: config_summary(res, kinds, splits) for lab, res in results.items()}
    drates = {lab: det_rates(d, kinds) for lab, d in dets.items()}
    base_rel = next(r.release for r in runs if r.label == baseline)
    cmp_ = {
        r.label: paired(results[baseline], results[r.label])
        for r in runs if r.label != baseline and r.release == base_rel and r.usable
    }  # fmt: skip
    agree = agreement({k: v for k, v in results.items() if k != combine_label})
    summary: dict[str, Any] = {
        "method": "claim-level v2", "claims_sha256": sha, "threshold": THRESHOLD,
        "bootstrap": {"resamples": BOOT_N, "seed": BOOT_SEED}, "baseline": baseline,
        "agreement": agree, "v1": {"kappa": V1_KAPPA, "raw": V1_RAW},
        "summaries": summaries, "det_rates": drates, "mcnemar": cmp_,
        "n_claims_per_config": {
            lab: sum(r["n_claims"] for r in res.values()) for lab, res in results.items()
        },
        "unjudged_claims": {
            lab: sum(r["n_claims"] - r["n_judged"] for r in res.values())
            for lab, res in results.items()
        },
        "answers": {
            lab: {
                q: {k: v for k, v in r.items() if k != "consensus"} | {"claim_consensus": r["consensus"],
                    "kind": kinds[q], "split": splits.get(q), "checks": dets[lab][q]}
                for q, r in res.items()
            }
            for lab, res in results.items()
        },
        "wall_s": round(time.time() - t0, 1), "new_llm_calls": _log_len() - calls_before,
    }  # fmt: skip
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{stem}.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    (out_dir / f"{stem}.md").write_text(
        render(summary, runs, kinds, combine_label), encoding="utf-8"
    )
    return summary


def _log_len() -> int:
    """Lines in the llm call log, to count fresh (uncached) calls made by this process."""
    if not llm.LOG_PATH.exists():
        return 0
    with llm.LOG_PATH.open(encoding="utf-8") as f:
        return sum(1 for _ in f)


def render(
    s: dict[str, Any], runs: list[score.RunData], kinds: dict[str, str], combine: str | None
) -> str:
    labels = [r.label for r in runs] + ([combine] if combine else [])
    usable = {r.label for r in runs if r.usable}
    if combine:
        usable.add(combine)
    sm = s["summaries"]
    L: list[str] = [
        "# Evaluation results, claim-level scoring (v2)",
        "",
        (
            "Each answer is checked against the atomic claims in eval/gold_claims.yaml (frozen, "
            f"sha256 {s['claims_sha256'][:12]}). Two judges, haiku and local {judge.llm.OLLAMA_MODEL}, "
            "each say yes or no per claim, blind: they see the question, one claim and the answer "
            "text, never the other judge, the config or the gold answer. Claim consensus: both yes "
            "1, both no 0, split 0.5 (disputed). An answer is correct when its consensus fraction "
            f"is >= {s['threshold']} (fixed before looking at results). Accuracy is also given as "
            "the mean claim fraction. This is LLM consensus, not ground truth. out/results.md is "
            "the v1 method and is unchanged."
        ),
        "",
        "## Judge agreement, v1 against v2",
        "",
    ]
    a = s["agreement"]
    L += [
        score.md_table(
            ["method", "unit", "n pairs", "Cohen kappa", "raw agreement"],
            [
                [
                    "v1",
                    "answer, correct/partial/wrong",
                    "175",
                    f"{s['v1']['kappa']}",
                    f"{s['v1']['raw']}",
                ],
                [
                    "v2",
                    "claim, yes/no",
                    str(a["claim_pairs"]),
                    _k(a["claim_kappa"]),
                    _k(a["claim_raw"]),
                ],
                [
                    "v2",
                    f"answer, correct at >= {s['threshold']}, per judge",
                    str(a["answer_pairs"]),
                    _k(a["answer_kappa"]),
                    _k(a["answer_raw"]),
                ],
            ],
        ),
        "",
        (
            "v1 numbers are from out/results.md (judge consensus over 175 answers, three labels). "
            f"Claims judged yes: haiku {a['claim_yes']['haiku']}, qwen {a['claim_yes']['qwen']} "
            f"of {a['claim_pairs']}. Source: out/results_claims.json."
        ),
        "",
        "## Accuracy per config",
        "",
    ]
    for split, title in (("all", "All questions in scope"), ("test", "Test split"),
                         ("dev", "Dev split")):  # fmt: skip
        rows = []
        for lab in labels:
            if lab not in usable:
                rows.append([lab, "not run", "-", "-"])
                continue
            x = sm[lab][split]
            rows.append([lab, str(x["n"]), _ci(x["acc_binary"], x["acc_binary_ci"]),
                         _ci(x["acc_fraction"], x["acc_fraction_ci"])])  # fmt: skip
        L += [f"### {title}", "", score.md_table(
            ["config", "n questions", "accuracy, binary (95% CI)", "mean claim fraction (95% CI)"],
            rows), ""]  # fmt: skip
    L += [
        (
            f"CI: bootstrap, {s['bootstrap']['resamples']} resamples of questions, seed "
            f"{s['bootstrap']['seed']}. The R2 runs cover the R2 and R1->R2 questions, the R1 run the "
            "R1 ones; the combined row joins them. With n this small the intervals are wide."
        ),
        "",
        "### Per kind (all questions in scope)",
        "",
    ]
    ks = sorted(set(kinds.values()))
    rows = []
    for k in ks:
        row = [k]
        for lab in labels:
            x = sm[lab]["by_kind"].get(k) if lab in usable else None
            row.append("-" if not x else f"{_fmt(x['acc_binary'])} / {_fmt(x['acc_fraction'])} "
                       f"(n={x['n']})")  # fmt: skip
        rows.append(row)
    L += [score.md_table(["kind", *labels], rows), "", "Cells: binary / mean claim fraction.", ""]
    L += ["## Ablations against " + s["baseline"], ""]
    rows = []
    for lab, c in s["mcnemar"].items():
        d = sm[lab]["all"]["acc_binary"] - sm[s["baseline"]]["all"]["acc_binary"]
        rows.append([lab, str(c["n"]), str(c["both_correct"]), str(c["both_wrong"]),
                     str(c["full_only"]), str(c["ablated_only"]), f"{d:+.2f}", f"{c['p']:.3f}"])  # fmt: skip
    L += [
        score.md_table(
            [
                "config",
                "n common",
                "both correct",
                "both wrong",
                "full only correct",
                "ablated only correct",
                "binary acc diff vs full",
                "McNemar exact p",
            ],
            rows,
        ),
        "",
        (
            "McNemar: exact two-sided binomial on the discordant pairs. n is the number of questions "
            "both configs answered and both judges scored. Flips down are questions the ablation "
            "lost, flips up questions it won."
        ),
        "",
    ]
    for lab, c in s["mcnemar"].items():
        L.append(f"- {lab}: lost {', '.join(c['flipped_down']) or 'none'}; "
                 f"won {', '.join(c['flipped_up']) or 'none'}")  # fmt: skip
    L += ["", "Reading:", ""]
    for lab, c in s["mcnemar"].items():
        verdict = ("no detectable effect at this n" if c["p"] >= 0.05
                   else "a difference at p < 0.05")  # fmt: skip
        L.append(f"- {lab}: {c['full_only']} lost, {c['ablated_only']} won, p = {c['p']:.3f}, "
                 f"{verdict}.")  # fmt: skip
    L += ["", "## Deterministic checks (separate from the judge scores)", ""]
    names = ["unknown_stated", "missing_named", "both_values", "conflict_flagged",
             "release_stated", "locators_valid"]  # fmt: skip
    rows = []
    for nm in names:
        row = [nm]
        for lab in labels:
            d = s["det_rates"].get(lab, {}).get(nm) if lab in usable else None
            row.append("-" if not d else f"{d['rate']:.2f} ({d['pass']}/{d['n']})")
        rows.append(row)
    L += [score.md_table(["check", *labels], rows), ""]
    L += ["locators_valid per kind (pass/n):", ""]
    rows = []
    for k in ks:
        row = [k]
        for lab in labels:
            d = s["det_rates"].get(lab, {}).get("locators_valid") if lab in usable else None
            bk = (d or {}).get("by_kind", {}).get(k)
            row.append("-" if not bk else f"{bk[0]}/{bk[1]}")
        rows.append(row)
    L += [score.md_table(["kind", *labels], rows), "",
          ("Rules are in the docstring of brain/claims.py. They read the answer text only and "
          "were not tuned on system answers. unknown_stated, missing_named, both_values and "
          "conflict_flagged apply to one kind each; release_stated to every question that "
          "names 0.30 or 0.31."), ""]  # fmt: skip
    L += ["## Calls and tokens per answer", "", score.cost_table(runs), "",
          ("From out/eval/<run>/answers.jsonl and run.json, as in out/results.md. Wall times "
          "are indicative. Comparability per run, read from the run log and answers.jsonl "
          "(brain/runnotes.py):"), ""]  # fmt: skip
    L += [f"- {n}" for n in runnotes.run_notes(score.OUT, [r.name for r in runs if r.usable])]
    L += [""]
    cnt = Counter({k: v for k, v in s["unjudged_claims"].items()})
    L += [
        "## Run notes",
        "",
        (
            f"- claims judged per config: {s['n_claims_per_config']}; unjudged (a judge gave no "
            f"usable verdict): {dict(cnt)}"
        ),
        (
            f"- rescoring wall time {s['wall_s']} s, new LLM log lines {s['new_llm_calls']} "
            "(cached calls also log a line)"
        ),
        "- repeats=1 per run, so there is no run-to-run variance estimate.",
        f"- generated {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())} by `brain rescore`.",
        "",
    ]
    return "\n".join(L)


def _k(x: float | None) -> str:
    return "-" if x is None else f"{x:.3f}"


def main_log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)
