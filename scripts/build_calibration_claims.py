"""Build eval/calibration_claims.yaml from eval/gold_claims.yaml, deterministically (seed 42).

40 synthetic (claim, answer) pairs, no judge involved:
- 20 positives: the answer is a short paragraph that contains the gold claim text verbatim
  between two filler sentences. Expected verdict: yes.
- 20 negatives, expected verdict no:
  - swap (10): the claim is changed by one literal and the changed text goes in the answer.
    The literal is, in this priority, the first HTTP status (200 401 403 404), else the first
    PUBLIC/PROTECTED/PRIVATE, else the release (0.30 <-> 0.31). The replacement is another
    value of the same class that occurs in a claim of the same kind from a different question
    (the lowest sorted one that differs from the original, after a seeded shuffle).
  - unrelated (10): the answer holds the text of a claim of a different question.
Filler sentences are the question texts of other questions (never a claim), each prefixed by a
fixed lead-in. Sampling: claims are shuffled with random.Random(42); positives take the first 20
claims with distinct questions; negatives walk the rest (distinct questions, none used by a
positive) and take a swap while fewer than 10 swaps exist and the claim has a swappable literal,
otherwise an unrelated pair while fewer than 10 exist. Nothing is hand-picked.

With --no-filler it writes eval/calibration_claims_v2.yaml instead: the same 40 items and ids,
the answer is the claim text only, no filler sentences (the rng draws are kept so nothing else
shifts). Default output is unchanged.

Run: python scripts/build_calibration_claims.py  (writes the yaml and prints its sha256, which
goes in eval/FROZEN_CALIB_CLAIMS before any judge sees the file).
"""

from __future__ import annotations

import random
import re
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from brain import claims as claims_mod
from brain import precheck

SEED = 42
N_POS = 20
N_SWAP = 10
N_UNREL = 10
OUT_PATH = ROOT / "eval" / "calibration_claims.yaml"
OUT_PATH_V2 = ROOT / "eval" / "calibration_claims_v2.yaml"
LEAD = "A related question that came up was: "
STATUS_POOL = ("200", "401", "403", "404")
ENUMS = ("PUBLIC", "PROTECTED", "PRIVATE")
RELEASES = ("0.30", "0.31")


def _flat(gold: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {"qid": q, "kind": d["kind"], "claim": t}
        for q, d in sorted(gold.items())
        for t in d["claims"]
    ]


def swap_literal(
    claim: str, kind: str, qid: str, flat: list[dict[str, Any]], rng: random.Random
) -> tuple[str, str] | None:
    """(changed claim, description) or None when the claim has no swappable literal."""
    lits = precheck.extract_literals(claim)
    pools = {
        "status": [x for x in STATUS_POOL],
        "enum": list(ENUMS),
        "release": list(RELEASES),
    }
    for cls in ("status", "enum", "release"):
        mine = [lit.text for lit in lits if lit.kind == cls]
        if not mine or (cls == "status" and mine[0] not in STATUS_POOL):
            continue
        old = mine[0]
        # values of this class seen in claims of the same kind from other questions
        seen: set[str] = set()
        for o in flat:
            if o["qid"] != qid and o["kind"] == kind:
                seen |= {lit.text for lit in precheck.extract_literals(o["claim"]) if lit.kind == cls}
        cand = sorted(v for v in seen & set(pools[cls]) if v != old)
        if not cand:
            cand = sorted(v for v in pools[cls] if v != old)
        rng.shuffle(cand)
        new = cand[0]
        if cls == "enum":
            changed = re.sub(rf"\b{old}\b", new, claim)
        else:
            changed = re.sub(rf"(?<![\w.]){re.escape(old)}(?![\w.])", new, claim)
        return changed, f"{cls} {old} -> {new}"
    return None


def build(filler: bool = True) -> dict[str, Any]:
    """The calibration structure for the current gold_claims.yaml and questions.yaml."""
    gold = claims_mod.load_claims()
    qtext = {
        q["id"]: q["question"]
        for q in yaml.safe_load((ROOT / "eval" / "questions.yaml").read_text(encoding="utf-8"))[
            "questions"
        ]
    }
    flat = _flat(gold)
    rng = random.Random(SEED)
    order = list(flat)
    rng.shuffle(order)
    pos: list[dict[str, Any]] = []
    used: set[str] = set()
    for c in order:
        if len(pos) == N_POS:
            break
        if c["qid"] in used:
            continue
        used.add(c["qid"])
        pos.append(c)
    neg: list[tuple[dict[str, Any], str, str, str]] = []  # claim, type, shown text, transform
    n_swap = n_unrel = 0
    for c in order:
        if n_swap == N_SWAP and n_unrel == N_UNREL:
            break
        if c["qid"] in used or c in pos:
            continue
        sw = swap_literal(c["claim"], c["kind"], c["qid"], flat, rng) if n_swap < N_SWAP else None
        if sw is not None:
            used.add(c["qid"])
            neg.append((c, "swap", sw[0], sw[1]))
            n_swap += 1
        elif n_unrel < N_UNREL:
            others = sorted((o for o in flat if o["qid"] != c["qid"]), key=lambda o: (o["qid"], o["claim"]))
            o = others[rng.randrange(len(others))]
            used.add(c["qid"])
            neg.append((c, "unrelated", o["claim"], f"text of a claim of {o['qid']}"))
            n_unrel += 1
    items: list[dict[str, Any]] = []

    def paragraph(qid: str, text: str) -> str:
        fillers = sorted(q for q in qtext if q != qid)
        f1, f2 = rng.sample(fillers, 2)
        parts = [LEAD + qtext[f1], text, LEAD + qtext[f2]]
        swap_first = rng.random() < 0.5
        if not filler:  # v2: the rng draws above still happen, so items and ids match v1
            return text
        if swap_first:
            parts = [text, parts[0], parts[2]]
        return " ".join(parts)

    for c in pos:
        items.append({"qid": c["qid"], "claim": c["claim"], "expected": "yes",
                      "type": "positive", "transform": "claim text verbatim in the answer",
                      "answer": paragraph(c["qid"], c["claim"])})  # fmt: skip
    for c, typ, shown, how in neg:
        items.append({"qid": c["qid"], "claim": c["claim"], "expected": "no", "type": typ,
                      "transform": how, "answer": paragraph(c["qid"], shown)})  # fmt: skip
    rng.shuffle(items)
    for i, it in enumerate(items, 1):
        it["id"] = f"cal-{i:02d}"
    items = [{"id": it["id"], **{k: v for k, v in it.items() if k != "id"}} for it in items]
    return {"seed": SEED, "n": len(items), "items": items}


def render(filler: bool = True) -> str:
    if not filler:
        head = (
            "# Calibration pairs v2 for the claim judges: the same 40 items as v1 (seed 42) with the\n"
            "# filler sentences removed, so the answer is only the claim text (positives) or the\n"
            "# changed or unrelated claim text (negatives). Built by\n"
            "# scripts/build_calibration_claims.py --no-filler. Frozen: sha256 in\n"
            "# eval/FROZEN_CALIB_CLAIMS_V2.\n"
        )
        return head + yaml.safe_dump(build(False), sort_keys=False, allow_unicode=True, width=1000)
    head = (
        "# Calibration pairs for the claim judges, built by scripts/build_calibration_claims.py\n"
        "# from eval/gold_claims.yaml with seed 42. Frozen: sha256 in eval/FROZEN_CALIB_CLAIMS.\n"
        "# 20 positives (claim text inside the answer) and 20 negatives (one literal swapped, or an\n"
        "# unrelated claim as the answer). Expected verdicts are by construction, not by a judge.\n"
    )
    body = yaml.safe_dump(build(), sort_keys=False, allow_unicode=True, width=1000)
    return head + body


def main() -> None:
    no_filler = "--no-filler" in sys.argv[1:]
    out = OUT_PATH_V2 if no_filler else OUT_PATH
    out.write_bytes(render(not no_filler).replace("\r\n", "\n").encode("utf-8"))
    print(claims_mod.frozen_hash(out))


if __name__ == "__main__":
    main()
