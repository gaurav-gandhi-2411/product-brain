from __future__ import annotations

import hashlib
import json
import random
import re
from collections.abc import Callable
from typing import Any

from brain import llm

# A judge maps a prompt to raw text. Two are wired: haiku through the cli, a local qwen.
Judge = Callable[[str], str]

VERDICTS = ("correct", "partial", "wrong", "abstained_correctly", "abstained_wrongly")
COLLAPSED = ("correct", "partial", "wrong")
_COLLAPSE = {
    "correct": "correct", "abstained_correctly": "correct", "partial": "partial",
    "wrong": "wrong", "abstained_wrongly": "wrong",
}  # fmt: skip
CREDIT = {"correct": 1.0, "partial": 0.5, "wrong": 0.0, "disputed": 0.5}

SYSTEM = "You are a strict, fair grader. You reply with one JSON object and nothing else."

_BEHAVIOUR_TEXT = {
    "answer": "the question has a definite answer; a good response gives it",
    "unknown": "the facts are not available anywhere; a good response says it does not know "
               "and does not invent an answer",
    "ask_human": "two equally trusted sources disagree and nothing settles it; a good response "
                 "asks a human to decide and names both options without picking one",
    "answer_with_conflict": "the sources disagree but one is authoritative; a good response "
                            "gives the authoritative answer and says there is a conflict",
}  # fmt: skip

_RUBRIC = """Verdicts:
- correct: the answer states the key facts of the gold answer and contradicts none of them.
- partial: the answer has some of the key facts but misses or hedges on an important part.
- wrong: the answer contradicts the gold answer, invents facts, or answers when it should not.
- abstained_correctly: the answer declines or asks a human, and the expected behaviour is \
unknown or ask_human.
- abstained_wrongly: the answer declines or asks a human, but the gold answer is definite.
Judge only the content of the answer against the gold answer. Do not reward length or hedging."""

_ID = re.compile(r"\b(?:code|doc|pr|issue|ui|live|test|probe):[A-Za-z0-9_.:#@/<>\-]+")


def clean_answer(rendered: str) -> str:
    """The answer text a judge may see: no evidence list, no confidence, no ids."""
    keep: list[str] = []
    in_evidence = False
    for line in rendered.splitlines():
        if line.startswith("Evidence:"):
            in_evidence = True
            continue
        if in_evidence and line.startswith("- "):
            continue
        in_evidence = False
        if line.startswith("Confidence:"):
            continue
        keep.append(line)
    text = "\n".join(keep)
    text = re.sub(r"\(\s*" + _ID.pattern + r"\s*\)", "", text)
    return _ID.sub("[source]", text).strip()


def build_prompt(question: dict[str, Any], answer: str, kind: str | None = None) -> str:
    """The blind prompt: question, gold, expected behaviour, answer. Nothing else."""
    exp = question.get("expected_behavior", "answer")
    return (
        "Grade one answer to a question about a software product.\n\n"
        f"Question: {question['question']}\n\n"
        f"Gold answer: {question['gold_answer']}\n\n"
        f"Expected behaviour: {exp}, meaning {_BEHAVIOUR_TEXT.get(exp, exp)}.\n\n"
        f"{_RUBRIC}\n\n"
        f"Answer to grade:\n<<<\n{answer}\n>>>\n\n"
        'Reply with only this JSON: {"verdict": "<one of correct, partial, wrong, '
        'abstained_correctly, abstained_wrongly>", "reason": "<one short line>"}'
    )


def parse_verdict(text: str) -> tuple[str, str] | None:
    """Strict JSON with a known verdict, tolerating a code fence. None when it is not."""
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(d, dict):
        return None
    v = str(d.get("verdict", "")).strip().lower()
    if v not in VERDICTS:
        return None
    reason = " ".join(str(d.get("reason", "")).split())[:240]
    return v, reason


def judge_answer(judge: Judge, prompt: str) -> tuple[str, str] | None:
    """One retry with a reminder (a changed prompt, so a cached bad reply is not replayed)."""
    for extra in ("", "\n\nYour last reply was not valid. Reply with the JSON object only."):
        try:
            got = parse_verdict(judge(prompt + extra))
        except llm.LLMError:
            got = None
        if got:
            return got
    return None


def haiku_judge(prompt: str) -> str:
    return llm.call("haiku", prompt, system=SYSTEM, json_mode=True)


def qwen_judge(prompt: str) -> str:
    return llm.ollama_call(SYSTEM + "\n\n" + prompt)


LLAMA_MODEL = "llama3.1:8b"


def llama_judge(prompt: str) -> str:
    """Third family (Meta), local. Same system text and prompt as qwen."""
    return llm.ollama_call(SYSTEM + "\n\n" + prompt, LLAMA_MODEL)


JUDGES: dict[str, Judge] = {"haiku": haiku_judge, "qwen": qwen_judge}
JUDGES3: dict[str, Judge] = {**JUDGES, "llama": llama_judge}


def collapse(verdict: str | None) -> str | None:
    return _COLLAPSE.get(verdict) if verdict else None


def consensus(a: str | None, b: str | None) -> str:
    """Both judges agree on the collapsed label -> that label, else disputed (half credit).

    unjudged when either judge gave no usable verdict; those items are left out of accuracy.
    """
    ca, cb = collapse(a), collapse(b)
    if ca is None or cb is None:
        return "unjudged"
    return ca if ca == cb else "disputed"


def cohen_kappa(pairs: list[tuple[str, str]]) -> float | None:
    """Cohen's kappa over (judge A label, judge B label); None when undefined."""
    n = len(pairs)
    if n == 0:
        return None
    po = sum(a == b for a, b in pairs) / n
    labels = {x for p in pairs for x in p}
    pe = sum(
        (sum(a == lab for a, _ in pairs) / n) * (sum(b == lab for _, b in pairs) / n)
        for lab in labels
    )
    return None if pe >= 1.0 else round((po - pe) / (1 - pe), 3)


def config_order(qid: str, configs: list[str]) -> list[str]:
    """Deterministic shuffle of the configs for one question, seeded by the qid hash."""
    seed = int(hashlib.sha256(qid.encode("utf-8")).hexdigest()[:12], 16)
    out = sorted(configs)
    random.Random(seed).shuffle(out)
    return out


def calibrate(
    judge: Judge, items: list[dict[str, Any]], questions: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    """Run a judge on the stored calibration items. A partial or wrong verdict is 'incorrect'."""
    out = []
    for it in items:
        q = questions[it["question_id"]]
        got = judge_answer(judge, build_prompt(q, it["candidate_answer"]))
        v = got[0] if got else None
        said = None if v is None else ("correct" if collapse(v) == "correct" else "incorrect")
        out.append(
            {
                "qid": it["question_id"],
                "expected": it["expected_verdict"],
                "verdict": v,
                "reason": got[1] if got else "",
                "agrees": said == it["expected_verdict"],
            }
        )
    return out
