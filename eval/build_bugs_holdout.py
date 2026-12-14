"""Build eval/bugs_holdout.json, the held-out triage set, from usememos/memos issues.

Same method as build_bugs.py (and it reuses that module's fetch, masking and verbatim-quote
code): the labels and quotes below are hand-curated from reading each thread, this script only
fetches, masks, checks every quote is verbatim in its source, and writes the file. Needs network
and an authenticated gh. Run once; the output is then frozen (eval/FROZEN_BUGS_HOLDOUT).
No repro was run for any item, so every repro block is not_run.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import build_bugs as bb

from brain.redact import mask

OUT = Path(__file__).with_name("bugs_holdout.json")
ev = bb.ev
NOT_RUN = {"r1": "not_run", "r2": "not_run", "observation_ids": []}

SPEC: list[dict] = [
    {
        "n": 6316,
        "label": "regression",
        "topic": "attachments",
        "in_slice": True,
        "conf": "medium",
        "basis": "fix_pr_text+git_history",
        "rtype": "pr",
        "fix_pr": 6324,
        "note": "main-branch regression only: introduced 2026-09-11 (98d8322) and fixed 2026-09-14, "
        "both inside v0.31.0-rc.2, so no stable tag shipped it broken. Reported against main, "
        "not against a release. R1 has the remove button in AttachmentListEditor.tsx. Not run live.",
        "ev": [
            ev(
                "pr_body",
                "pr:6324",
                "The remove button for attachments in the memo editor never shows up on desktop, so "
                "it looks like attachments can no longer be removed.",
            ),
            ev(
                "pr_body",
                "pr:6324",
                "98d8322 moved the editor rows onto shared helpers in `MetadataSection.tsx`.",
            ),
            ev("issue_body", "body", "It's currently no longer possible to delete an attachment"),
            ev(
                "r1_code",
                "r1:web/src/components/MemoMetadata/Attachment/AttachmentListEditor.tsx",
                'title="Remove" aria-label="Remove attachment"',
            ),
        ],
    },
    {
        "n": 6119,
        "label": "regression",
        "topic": "other",
        "in_slice": False,
        "conf": "medium",
        "basis": "reporter_report+fix_commit",
        "rtype": "maintainer_statement",
        "fix_commit": "b4fefa94d",
        "note": "regression against v0.29.1, not against R1: the reporter names v0.29.1 as the "
        "previous working version and v0.30 (R1 itself) as broken, so it is broken at R1. Kept "
        "as a regression because the report states it worked before and the maintainer fixed it, "
        "but it is not an R1-versus-later diff. Not run live (needs a browser).",
        "regression_baseline": "v0.29.1",
        "ev": [
            ev(
                "issue_body",
                "body",
                "With the latest version v0.30 and it's new editor it's not possible anymore to "
                "paste in emojis?",
            ),
            ev("issue_body", "body", "Previous Version v0.29.1"),
            ev(
                "maintainer_comment",
                "comment:johnnyjoygh",
                "Fixed in https://github.com/usememos/memos/commit/"
                "b4fefa94d72cd381ccdd1dcb359ade0371203cce",
            ),
        ],
    },
    {
        "n": 6370,
        "label": "expected",
        "topic": "other",
        "in_slice": False,
        "conf": "medium",
        "basis": "maintainer_text",
        "rtype": "maintainer_statement",
        "note": "reads like a regression (the reporter says v0.30 worked on PostgreSQL 15) but the "
        "maintainer resolves it as an unsupported database version; closed not_planned",
        "ev": [
            ev("issue_body", "body", "v0.30 works fine with postgres:15, v0.31 does not."),
            ev(
                "maintainer_comment",
                "comment:boojack",
                "We test Memos with PostgreSQL 18, so we recommend upgrading your PostgreSQL 15 "
                "instance to 18 before restarting Memos.",
            ),
        ],
    },
    {
        "n": 6342,
        "label": "expected",
        "topic": "other",
        "in_slice": False,
        "conf": "high",
        "basis": "maintainer_text",
        "rtype": "maintainer_statement",
        "note": "SSO sign-in, auth-adjacent; closed not_planned as a deliberate security decision",
        "ev": [
            ev(
                "maintainer_comment",
                "comment:boojack",
                "We'd keep SSO linking explicit because matching usernames does not prove account "
                "ownership.",
            ),
            ev(
                "issue_body",
                "body",
                "That's deliberate (createSSOUser falls back to a UUID on a username collision",
            ),
        ],
    },
    {
        "n": 6407,
        "label": "expected",
        "topic": "attachments",
        "in_slice": True,
        "conf": "medium",
        "basis": "maintainer_text",
        "rtype": "maintainer_statement",
        "note": "storage config via deployment files; the docs example was wrong and the maintainer "
        "corrected the docs and told the reporter the valid value; closed not_planned. Deployment "
        "files did not exist at R1 and were removed again in 26.10.0",
        "ev": [
            ev(
                "maintainer_comment",
                "comment:boojack",
                'The docs example is now corrected. For deployment files, use "type": '
                '"STORAGE_TYPE_S3".',
            ),
            ev(
                "issue_body",
                "body",
                "failed to decode protobuf JSON; verify field names, value types, and JSON syntax",
            ),
        ],
    },
    {
        "n": 6689,
        "label": "bug_not_regression",
        "topic": "spaces",
        "in_slice": True,
        "conf": "high",
        "basis": "fix_pr_text",
        "rtype": "pr",
        "fix_pr": 6690,
        "reason": "Spaces do not exist at R1 (GET /api/v1/spaces is 404 on v0.30.0, "
        "docs/decisions.md D1), so the Space visibility popover was never correct there.",
        "ev": [
            ev(
                "pr_body",
                "pr:6690",
                "For memos shared with Space members, the visibility popover displayed `Everyone in "
                "{{space}}` because the translation was missing the Space title.",
            ),
            ev(
                "issue_body",
                "body",
                "The `memo.visibility.space-description` translation string is not passed the "
                "expected `{{space}}` param, when used in the visibility popover",
            ),
        ],
    },
    {
        "n": 6283,
        "label": "bug_not_regression",
        "topic": "attachments",
        "in_slice": True,
        "conf": "high",
        "basis": "fix_pr_text",
        "rtype": "pr",
        "fix_pr": 6286,
        "reason": "R1's CreateAttachment already takes the whole file as request content and sets "
        "create.Blob from it, so the upload was buffered in memory at R1 too.",
        "ev": [
            ev(
                "pr_body",
                "pr:6286",
                "Large web uploads currently load the entire file into browser and server memory "
                "before saving it.",
            ),
            ev(
                "r1_code",
                "r1:server/router/api/v1/attachment_service.go",
                "create.Size = int64(size) create.Blob = request.Attachment.Content",
            ),
        ],
    },
    {
        "n": 6139,
        "label": "bug_not_regression",
        "topic": "other",
        "in_slice": False,
        "conf": "high",
        "basis": "fix_pr_text",
        "rtype": "pr",
        "fix_pr": 6156,
        "note": "MCP tool output for memos with attachments; reported against v0.30.0 itself",
        "reason": "R1 builds the gateway mux with runtime.NewServeMux and no marshaler option, so "
        "unset message fields already serialized as null at R1; the report is against v0.30.0.",
        "ev": [
            ev(
                "pr_body",
                "pr:6156",
                "grpc-gateway's default marshaler uses `EmitUnpopulated`, which writes `null` for "
                "every unset message field.",
            ),
            ev(
                "r1_code",
                "r1:server/router/api/v1/v1.go",
                "gwMux := runtime.NewServeMux( runtime.WithMiddlewares(gatewayAuthMiddleware), )",
            ),
        ],
    },
]


def main() -> int:
    items = []
    for i, spec in enumerate(SPEC, start=1):
        n = spec["n"]
        iss = json.loads(bb.gh(f"repos/{bb.REPO}/issues/{n}"))
        if iss["created_at"] < "2026-07-26":
            raise SystemExit(f"#{n}: created before R1")
        comments = json.loads(
            "["
            + ",".join(
                bb.gh(
                    f"repos/{bb.REPO}/issues/{n}/comments", ".[]|{id,u:.user.login,b:.body}"
                ).splitlines()
            )
            + "]"
        )
        prs: dict[int, dict] = {}
        want = {int(e["src"][3:]) for e in spec["ev"] if e["src"].startswith("pr:")}
        for pn in want | ({spec["fix_pr"]} if spec.get("fix_pr") else set()):
            prs[pn] = json.loads(bb.gh(f"repos/{bb.REPO}/pulls/{pn}"))
        evidence = []
        for e in spec["ev"]:
            src = e["src"]
            url = iss["html_url"]
            if src == "body":
                text = iss["body"] or ""
            elif src.startswith("comment:"):
                cs = [
                    c
                    for c in comments
                    if c["u"] == src[8:] and bb.norm(e["quote"]) in bb.norm(c["b"])
                ]
                if not cs:
                    raise SystemExit(f"#{n}: quote not found in comments by {src}: {e['quote']}")
                text, url = cs[0]["b"], f"{iss['html_url']}#issuecomment-{cs[0]['id']}"
            elif src.startswith("pr:"):
                p = prs[int(src[3:])]
                text, url = p["body"] or "", p["html_url"]
            else:
                path = src[3:]
                text = subprocess.run(
                    ["git", "-C", bb.UP, "show", f"v0.30.0:{path}"],
                    check=False,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                ).stdout
                url = f"https://github.com/{bb.REPO}/blob/v0.30.0/{path}"
            if not text or bb.norm(e["quote"]) not in bb.norm(text):
                raise SystemExit(f"#{n}: quote not verbatim in {src}: {e['quote']}")
            if len(e["quote"]) > 300:
                raise SystemExit(f"#{n}: quote too long in {src}")
            evidence.append({"kind": e["kind"], "ref": src, "quote": mask(e["quote"]), "url": url})
        fix_pr = spec.get("fix_pr")
        shipped = stable = merged = pr_title = sha = None
        if fix_pr:
            p = prs[fix_pr]
            if not p["merged"]:
                raise SystemExit(f"#{n}: fix PR {fix_pr} is not merged")
            sha, merged, pr_title = p["merge_commit_sha"], p["merged_at"], p["title"]
        elif spec.get("fix_commit"):
            sha = json.loads(bb.gh(f"repos/{bb.REPO}/commits/{spec['fix_commit']}"))["sha"]
            merged = json.loads(bb.gh(f"repos/{bb.REPO}/commits/{sha}"))["commit"]["committer"][
                "date"
            ]
        if sha:
            shipped = bb.first_tag(sha, bb.ALL_TAGS)
            stable = bb.first_tag(sha, bb.STABLE)
        res = {"type": spec["rtype"], "evidence": evidence, "fix_pr": fix_pr, "shipped_in": shipped}
        if sha:
            res.update(
                {
                    "shipped_in_stable": stable,
                    "merged_at": merged,
                    "fix_title": pr_title,
                    "fix_commit": sha[:9],
                }
            )
        item = {
            "id": f"hold-{i:02d}",
            "issue_number": n,
            "url": iss["html_url"],
            "title": iss["title"],
            "body": mask(iss["body"] or "")[:1500],
            "created_at": iss["created_at"],
            "closed_at": iss["closed_at"],
            "reported_against": bb.version_of(iss["body"] or ""),
            "pre_R1": iss["created_at"] < "2026-07-26",
            "reference_label": spec["label"],
            "resolution": res,
            "slice_topic": spec["topic"],
            "label_confidence": spec["conf"],
            "label_basis": spec["basis"],
            "in_slice": spec["in_slice"],
            "repro": NOT_RUN,
        }
        if spec.get("note"):
            item["note"] = spec["note"]
        if spec.get("regression_baseline"):
            item["regression_baseline"] = spec["regression_baseline"]
        if spec["label"] == "bug_not_regression":
            item["not_regression_reason"] = spec["reason"]
        items.append(item)
        print(item["id"], n, spec["label"], item["reported_against"], shipped, stable)
    OUT.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
