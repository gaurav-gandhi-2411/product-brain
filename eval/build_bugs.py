"""Build eval/bugs.json from usememos/memos issues.

The labels and quotes below are hand-curated from reading each thread. This script only fetches
the thread, masks it, checks that every quote is verbatim in its source, and writes the file.
It needs network and an authenticated gh. Run once; the output is then frozen (eval/FROZEN_BUGS).
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from brain.redact import mask

REPO = "usememos/memos"
UP = "D:/ml-projects/_upstream/memos"
OUT = Path(__file__).with_name("bugs.json")
STABLE = ["v0.31.0", "26.10.0", "26.11.0", "26.11.1", "26.11.2", "26.11.3"]
ALL_TAGS = [
    "v0.31.0-rc.1",
    "v0.31.0-rc.2",
    "v0.31.0",
    "26.10-rc.1",
    "26.10.0-rc.2",
    "26.10.0",
    "26.11.0",
    "26.11.1",
    "26.11.2",
    "26.11.3",
    "26.12.0-rc.1",
]


def ev(kind: str, src: str, quote: str) -> dict:
    return {"kind": kind, "src": src, "quote": quote}


# issue -> curated record. src: body | comment:<login> | pr:<n> | r1:<path in v0.30.0>
SPEC: list[dict] = [
    {
        "n": 6131,
        "label": "expected",
        "topic": "access_mode",
        "conf": "high",
        "rtype": "maintainer_statement",
        "ev": [
            ev(
                "maintainer_comment",
                "comment:boojack",
                "instances without it now run in private mode, so anonymous visitors are redirected "
                "to sign-in. Set it to your public instance URL to keep the previous behavior.",
            ),
            ev("reporter_confirms", "comment:ilsh1964", "and it works perfect"),
        ],
    },
    {
        "n": 6140,
        "label": "duplicate",
        "topic": "access_mode",
        "conf": "high",
        "rtype": "duplicate",
        "dup_of": 6131,
        "ev": [
            ev(
                "maintainer_comment",
                "comment:johnnyjoygh",
                "Please check if it's similar problem to https://github.com/usememos/memos/issues/6131",
            ),
            ev(
                "reporter_confirms",
                "comment:diegoaragunde",
                "`MEMOS_INSTANCE_URL` was the missing piece.",
            ),
        ],
    },
    {
        "n": 6128,
        "label": "fix_not_regression",
        "topic": "share",
        "conf": "medium",
        "rtype": "pr",
        "fix_pr": 6155,
        "ev": [
            ev(
                "pr_body",
                "pr:6155",
                "The thumbnail and motion-clip URL builders (`getAttachmentThumbnailUrl`, "
                "`getAttachmentMotionClipUrl`) ignored `externalLink` entirely and always built "
                "`?thumbnail=true` without the token, so anonymous viewers got 401s on every inline "
                "preview.",
            ),
            ev(
                "r1_code",
                "r1:web/src/utils/attachment.ts",
                "export const getAttachmentThumbnailUrl = (attachment: Attachment) => { return "
                "`${window.location.origin}/file/${attachment.name}/${attachment.filename}"
                "?thumbnail=true`; };",
            ),
        ],
    },
    {
        "n": 6268,
        "label": "fix_not_regression",
        "topic": "attachments",
        "conf": "low",
        "rtype": "pr",
        "fix_pr": 6210,
        "ev": [
            ev(
                "maintainer_comment",
                "comment:boojack",
                "#6210 removes stored presigned URLs and serves S3 attachments through Memos, so "
                "manual URL refresh is no longer needed.",
            ),
            ev(
                "issue_body",
                "body",
                "It is a automatic action while it will not start until links are 4 days before "
                "expiration.",
            ),
        ],
    },
    {
        "n": 6366,
        "label": "expected",
        "topic": "spaces",
        "conf": "low",
        "rtype": "maintainer_statement",
        "note": "maintainer also shipped #6378 to make Home/Explore clearer; reference label is the "
        "maintainer's explanation, not a code fix",
        "ev": [
            ev(
                "maintainer_comment",
                "comment:boojack",
                "Home shows your memos. - Explore shows all memos you can access, including your own.",
            ),
            ev(
                "reporter_comment",
                "comment:rbock44",
                "In hindsight it may be a feature :-) Switching to explore shows all messages and "
                "home only shows the ones that are mine.",
            ),
        ],
    },
    {
        "n": 6489,
        "label": "fix_not_regression",
        "topic": "visibility",
        "conf": "medium",
        "rtype": "pr",
        "fix_pr": 6491,
        "ev": [
            ev(
                "pr_body",
                "pr:6491",
                "It returned the first admin's user object to every caller, which disclosed the "
                "admin's username to anyone who could reach the instance.",
            ),
            ev(
                "r1_code",
                "r1:server/router/api/v1/instance_service.go",
                "Admin: admin, // for display only; may be nil even on a populated instance",
            ),
        ],
    },
    {
        "n": 6573,
        "label": "fix_not_regression",
        "topic": "attachments",
        "conf": "medium",
        "rtype": "pr",
        "fix_pr": 6574,
        "ev": [
            ev(
                "pr_body",
                "pr:6574",
                "attachments whose `storage_type` is `EXTERNAL` are served by the file route as "
                "**HTTP 200 with `Content-Length: 0`**.",
            ),
            ev(
                "r1_code",
                "r1:server/router/fileserver/fileserver.go",
                "default: // Database storage fallback. modTime := time.Unix(attachment.UpdatedTs, 0) "
                "http.ServeContent(c.Response(), c.Request(), attachment.Filename, modTime, "
                "bytes.NewReader(attachment.Blob))",
            ),
        ],
    },
    {
        "n": 6575,
        "ver": "26.11.0",
        "label": "fix_not_regression",
        "topic": "share",
        "conf": "medium",
        "rtype": "pr",
        "fix_pr": 6576,
        "ev": [
            ev(
                "pr_body",
                "pr:6576",
                "`navigator.clipboard` only exists in secure contexts (HTTPS / localhost), so on a "
                "plain-HTTP self-hosted instance (`http://192.168.x.x:5230`) it is `undefined`",
            ),
            ev(
                "r1_code",
                "r1:web/src/components/MemoDetailSidebar/MemoSharePanel.tsx",
                "await navigator.clipboard.writeText(url);",
            ),
        ],
    },
    {
        "n": 6605,
        "label": "fix_not_regression",
        "topic": "spaces",
        "conf": "high",
        "rtype": "maintainer_statement",
        "fix_commit": "1ef51894a",
        "note": "PR #6609 was closed unmerged; the maintainer landed the fix as a direct commit. "
        "Spaces do not exist at R1 (GET /api/v1/spaces is 404 on v0.30.0, docs/decisions.md D1)",
        "ev": [
            ev(
                "maintainer_comment",
                "comment:boojack",
                "Fixed in 1ef51894a. Verified with 40 Spaces.",
            ),
            ev(
                "issue_body",
                "body",
                "Starting with the eighth Space, the extra rows extend outside the popup and their "
                "text overlaps the labels in the left sidebar.",
            ),
        ],
    },
    {
        "n": 6736,
        "label": "expected",
        "topic": "access_mode",
        "conf": "low",
        "rtype": "maintainer_statement",
        "note": "the statement is from a contributor, not a core maintainer",
        "ev": [
            ev(
                "contributor_comment",
                "comment:g4lb",
                "This is by design. without a login, `/` opens Explore, which does not put pinned "
                "memos first",
            )
        ],
    },
    {
        "n": 6503,
        "label": "fix_not_regression",
        "topic": "other",
        "conf": "medium",
        "rtype": "pr",
        "fix_pr": 6504,
        "note": "auth-adjacent, not a visibility bug",
        "ev": [
            ev(
                "pr_body",
                "pr:6504",
                "That helper forces `text/plain; charset=utf-8` and adds `nosniff`, so clients that "
                "require a JSON media type could not parse the actual authentication failure.",
            ),
            ev(
                "r1_code",
                "r1:server/router/api/v1/v1.go",
                'http.Error(w, `{"code": 16, "message": "authentication required"}`, '
                "http.StatusUnauthorized)",
            ),
        ],
    },
    {
        "n": 6458,
        "label": "fix_not_regression",
        "topic": "other",
        "conf": "medium",
        "rtype": "pr",
        "fix_pr": 6461,
        "note": "auth-adjacent, not a visibility bug",
        "ev": [
            ev(
                "pr_body",
                "pr:6461",
                "`resolveBearer` swallowed the error and returned anonymous. Clients got a bare 401 "
                "and the server logged nothing",
            ),
            ev(
                "r1_code",
                "r1:server/auth/authenticator.go",
                "if user, pat, err := a.AuthenticateByPAT(ctx, token); err == nil && user != nil {",
            ),
        ],
    },
    {
        "n": 6419,
        "label": "regression",
        "topic": "other",
        "conf": "high",
        "rtype": "pr",
        "fix_pr": 6424,
        "note": "outside the visibility slice (memo deletion); kept because it is the only clean "
        "regression-vs-R1 report found in the window",
        "ev": [
            ev(
                "pr_body",
                "pr:6424",
                "This regresses the behavior from #3491, where deleting a memo also deleted its "
                "comments.",
            ),
            ev(
                "r1_code",
                "r1:server/router/api/v1/memo_service.go",
                "// Delete memo comments first (store.DeleteMemo handles their relations and "
                "attachments)",
            ),
            ev(
                "issue_body",
                "body",
                "What happens in v0.31.0 : When I delete a memo, the comments are unparented",
            ),
        ],
    },
]


def gh(path: str, jq: str | None = None) -> str:
    args = ["gh", "api", path] + (["--jq", jq] if jq else [])
    r = subprocess.run(args, check=False, capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise SystemExit(f"gh failed: {path}: {r.stderr[:200]}")
    return r.stdout


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def first_tag(sha: str, tags: list[str]) -> str | None:
    for t in tags:
        st = gh(f"repos/{REPO}/compare/{t}...{sha}", ".status").strip()
        if st in ("behind", "identical"):
            return t
    return None


def version_of(body: str) -> str | None:
    m = re.search(r"###\s*Memos [Vv]ersion(?: Tested)?\s*\n+\s*(.+)", body or "")
    if not m:
        m = re.search(r"\*\*Version:\*\*\s*(\S+)", body or "")
    if not m:
        return None
    v = m.group(1).strip()
    # "Observed on ..." is prose about the reporter's setup, not a version they reported against
    if v.startswith(("TODO", "_No response_", "Observed")):
        return None
    m2 = re.search(r"v?\d+(?:\.\d+)+", v)
    return m2.group(0) if m2 else None


def main() -> int:
    items = []
    for i, spec in enumerate(SPEC, start=1):
        n = spec["n"]
        iss = json.loads(gh(f"repos/{REPO}/issues/{n}"))
        comments = json.loads(
            "["
            + ",".join(
                gh(
                    f"repos/{REPO}/issues/{n}/comments", ".[]|{id,u:.user.login,b:.body}"
                ).splitlines()
            )
            + "]"
        )
        prs: dict[int, dict] = {}
        want_prs = {int(e["src"][3:]) for e in spec["ev"] if e["src"].startswith("pr:")}
        for pn in want_prs | ({spec["fix_pr"]} if spec.get("fix_pr") else set()):
            prs[pn] = json.loads(gh(f"repos/{REPO}/pulls/{pn}"))
        evidence = []
        for e in spec["ev"]:
            src = e["src"]
            url = iss["html_url"]
            if src == "body":
                text = iss["body"] or ""
            elif src.startswith("comment:"):
                cs = [c for c in comments if c["u"] == src[8:] and norm(e["quote"]) in norm(c["b"])]
                if not cs:
                    raise SystemExit(f"#{n}: quote not found in comments by {src}: {e['quote']}")
                text, url = cs[0]["b"], f"{iss['html_url']}#issuecomment-{cs[0]['id']}"
            elif src.startswith("pr:"):
                p = prs[int(src[3:])]
                text, url = p["body"] or "", p["html_url"]
            else:
                path = src[3:]
                text = subprocess.run(
                    ["git", "-C", UP, "show", f"v0.30.0:{path}"],
                    check=False,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                ).stdout
                url = f"https://github.com/{REPO}/blob/v0.30.0/{path}"
            if not text or norm(e["quote"]) not in norm(text):
                raise SystemExit(f"#{n}: quote not verbatim in {src}: {e['quote']}")
            if len(e["quote"]) > 300:
                raise SystemExit(f"#{n}: quote too long in {src}")
            evidence.append({"kind": e["kind"], "ref": src, "quote": mask(e["quote"]), "url": url})
        fix_pr = spec.get("fix_pr")
        shipped = stable = None
        merged = None
        pr_title = None
        sha = None
        if fix_pr:
            p = prs[fix_pr]
            if not p["merged"]:
                raise SystemExit(f"#{n}: fix PR {fix_pr} is not merged")
            sha, merged, pr_title = p["merge_commit_sha"], p["merged_at"], p["title"]
        elif spec.get("fix_commit"):
            sha = json.loads(gh(f"repos/{REPO}/commits/{spec['fix_commit']}"))["sha"]
            merged = json.loads(gh(f"repos/{REPO}/commits/{sha}"))["commit"]["committer"]["date"]
        if sha:
            shipped = first_tag(sha, ALL_TAGS)
            stable = first_tag(sha, STABLE)
        body = mask(iss["body"] or "")[:1500]
        res = {"type": spec["rtype"], "evidence": evidence, "fix_pr": fix_pr, "shipped_in": shipped}
        if spec["rtype"] == "duplicate":
            res["duplicate_of"] = spec["dup_of"]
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
            "id": f"bug-{i:02d}",
            "issue_number": n,
            "url": iss["html_url"],
            "title": iss["title"],
            "body": body,
            "created_at": iss["created_at"],
            "closed_at": iss["closed_at"],
            "reported_against": spec.get("ver", version_of(iss["body"] or "")),
            "pre_R1": iss["created_at"] < "2026-07-26",
            "reference_label": spec["label"],
            "resolution": res,
            "slice_topic": spec["topic"],
            "label_confidence": spec["conf"],
        }
        if spec.get("note"):
            item["note"] = spec["note"]
        items.append(item)
        print(item["id"], n, spec["label"], item["reported_against"], shipped, stable)
    OUT.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
