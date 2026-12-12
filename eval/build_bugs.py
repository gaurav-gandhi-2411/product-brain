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
OBS = Path(__file__).with_name("bug_repro") / "observations.json"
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
        "label": "bug_not_regression",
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
        "label": "bug_not_regression",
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
        "label": "bug_not_regression",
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
        "label": "bug_not_regression",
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
        "label": "bug_not_regression",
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
        "label": "bug_not_regression",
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
        "label": "bug_not_regression",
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
        "label": "bug_not_regression",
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
    # v2 additions (bug-14 onwards)
    {
        "n": 6399,
        "label": "regression",
        "topic": "other",
        "conf": "high",
        "rtype": "maintainer_statement",
        "fix_commit": "0b3b5a699",
        "note": "link previews, outside the visibility slice; the fix is a direct commit, not a PR",
        "ev": [
            ev(
                "issue_body",
                "body",
                "In v0.30.0, Memos had a YouTube-specific fallback for www.youtube.com/watch URLs "
                "that generated the thumbnail from img.youtube.com.",
            ),
            ev(
                "r1_code",
                "r1:internal/httpgetter/html_meta.go",
                'meta.Image = fmt.Sprintf("https://img.youtube.com/vi/%s/mqdefault.jpg", vid)',
            ),
            ev(
                "maintainer_comment",
                "comment:johnnyjoygh",
                "when the first 512 KB lacks a title or image, it reads further, up to a 2 MB limit.",
            ),
        ],
    },
    {
        "n": 6603,
        "ver": "26.11.1",
        "label": "regression",
        "topic": "other",
        "conf": "high",
        "rtype": "pr",
        "fix_pr": 6571,
        "note": "database migration, outside the visibility slice; introduced in 26.11.1, so R2 "
        "(0.31.0) is not affected; the 0.30.0 and 0.31.0 images start on MariaDB",
        "ev": [
            ev(
                "issue_body",
                "body",
                "The released **26.11.1** image still embeds the pre-#6571 version of the MySQL "
                "26.11 migration, which selects `information_schema.STATISTICS.IS_VISIBLE`.",
            ),
            ev(
                "maintainer_comment",
                "comment:boojack",
                "I reproduced the failure on MariaDB 11.4.13 and verified that upgrading the same "
                "database to 26.11.2 succeeds without manual repair.",
            ),
            ev(
                "pr_body",
                "pr:6571",
                "Here's the error you get when you try to run this on MariaDB. It fails to apply "
                "migrations and exits.",
            ),
        ],
    },
    {
        "n": 6518,
        "label": "duplicate",
        "topic": "other",
        "conf": "medium",
        "rtype": "duplicate",
        "dup_of": 6455,
        "note": "closed by a maintainer with state_reason duplicate and no comment; the original is "
        "inferred from the matching report #6455 (still open)",
        "ev": [
            ev("closed_as_duplicate", "meta:state_reason", "duplicate"),
            ev("original_report", "issue:6455", "tag renaming no longer appears as an option"),
            ev("issue_body", "body", "Unable to Rename Tags"),
        ],
    },
    {
        "n": 6712,
        "label": "duplicate",
        "topic": "other",
        "conf": "medium",
        "rtype": "duplicate",
        "dup_of": 6711,
        "note": "auth-adjacent (SSO); closed by the reporter as a duplicate of their own twin "
        "report, which #6714 fixed",
        "ev": [
            ev("closed_as_duplicate", "meta:state_reason", "duplicate"),
            ev(
                "original_report",
                "issue:6711",
                "SSO sign-in fails at the userinfo request with HTTP 403",
            ),
            ev("issue_body", "body", "SSO sign-in fails at the userinfo request with HTTP 403"),
        ],
    },
    {
        "n": 6515,
        "label": "expected",
        "topic": "attachments",
        "conf": "medium",
        "rtype": "maintainer_statement",
        "note": "a documented breaking change in 26.10.0 (deployment-config files in /etc/secrets "
        "are no longer read); worked at R1 and R2, intentionally removed afterwards",
        "ev": [
            ev(
                "maintainer_comment",
                "comment:boojack",
                "That loader only overlaid the setting in memory and never stored it. It was "
                "removed in 26.10.0 by #6507",
            ),
            ev(
                "release_note",
                "release:26.10.0",
                "The deployment configuration files introduced in 0.31.0 (`memos-idp-*.json`, "
                "`memos-instance-setting-*.json`) are ignored, and the database values they "
                "overrode take effect again.",
            ),
            ev(
                "reporter_confirms",
                "comment:brandon1024",
                "I didn't catch the breaking changes in the release notes ahead of my upgrade.",
            ),
        ],
    },
    {
        "n": 6495,
        "ver": "v0.31.0",
        "label": "bug_not_regression",
        "topic": "other",
        "conf": "medium",
        "rtype": "maintainer_statement",
        "fix_commit": "3eeac84ea",
        "note": "MCP discovery, auth-adjacent; the fix is a direct commit that says Fixes #6495",
        "ev": [
            ev(
                "issue_body",
                "body",
                "Memos v0.31.0 serves the SPA HTML page (HTTP 200, `text/html`) for OAuth Protected "
                "Resource Metadata discovery paths",
            ),
            ev(
                "r1_code",
                "r1:server/router/frontend/frontend.go",
                'return requestPath == "/" || requestPath == "/index.html" || '
                'path.Ext(requestPath) == ""',
            ),
        ],
    },
    {
        "n": 6720,
        "ver": "0.31.0",
        "label": "bug_not_regression",
        "topic": "attachments",
        "conf": "high",
        "rtype": "pr",
        "fix_pr": 6721,
        "ev": [
            ev(
                "issue_body",
                "body",
                "When I click on the Export button to create a zip file with all my memos inside, "
                'I get an error "Failed to export memos".',
            ),
            ev(
                "pr_body",
                "pr:6721",
                'To reproduce, create an attachment with `type: "image/*"`, link it to a memo, '
                "and export that account.",
            ),
        ],
    },
    {
        "n": 6434,
        "label": "bug_not_regression",
        "topic": "other",
        "conf": "medium",
        "rtype": "pr",
        "fix_pr": 6457,
        "note": "web UI memo creation under a date filter; not run live (needs a browser)",
        "ev": [
            ev(
                "pr_body",
                "pr:6457",
                "Each save sent that same frozen value, so consecutive memos shared one "
                "`createTime` and lost their order within the day.",
            ),
            ev(
                "r1_code",
                "r1:web/src/pages/Home.tsx",
                "const defaultCreateTime = useMemo(() => "
                "deriveDefaultCreateTimeFromFilters(filters), [filters]);",
            ),
        ],
    },
]

NOT_RUN = {"r1": "not_run", "r2": "not_run", "observation_ids": []}


def _r(r1: str, r2: str, *obs: str) -> dict:
    return {"r1": r1, "r2": r2, "observation_ids": list(obs)}


# issue -> live-repro result (observation ids live in eval/bug_repro/observations.json) and, for
# bug_not_regression, the one-line reason the bug is not a regression.
EXTRA: dict[int, dict] = {
    6128: {
        "repro": _r("fails", "not_run", "obs-6128-r1-notoken", "obs-6128-r1"),
        "reason": "R1's getAttachmentThumbnailUrl already builds the URL without a share token, and "
        "the server answers that form with 401 (obs-6128-r1-notoken).",
    },
    6268: {
        "repro": NOT_RUN,
        "reason": "The report is about presigned S3 URLs that R1 already stores and lets expire; "
        "#6210 replaced the mechanism.",
    },
    6489: {
        "repro": _r("fails", "fails", "obs-6489-r1", "obs-6489-r2"),
        "reason": "R1 already returns the first admin to anonymous callers (obs-6489-r1).",
    },
    6573: {
        "repro": _r("fails", "fails", "obs-6573-r1", "obs-6573-r2"),
        "reason": "R1 already answers 200 with an empty body for these attachments (obs-6573-r1).",
    },
    6575: {
        "repro": NOT_RUN,
        "reason": "R1's share panel already calls navigator.clipboard.writeText unguarded, which "
        "is undefined over plain HTTP.",
    },
    6605: {
        "repro": _r("not_run", "not_run", "obs-6605-r1", "obs-6605-r2"),
        "reason": "Spaces do not exist at R1: /api/v1/spaces is 404 there (obs-6605-r1).",
    },
    6503: {
        "repro": _r("fails", "fails", "obs-6503-r1", "obs-6503-r2"),
        "reason": "R1 already sends auth errors as text/plain (obs-6503-r1).",
    },
    6458: {
        "repro": NOT_RUN,
        "reason": "R1's resolveBearer already swallows PAT store errors and returns anonymous.",
    },
    6495: {
        "repro": _r(
            "fails", "fails", "obs-6495-r1", "obs-6495-r1-b", "obs-6495-r2", "obs-6495-r2-b"
        ),
        "reason": "R1 already answers the OAuth discovery paths with the SPA page, 200 text/html "
        "(obs-6495-r1).",
    },
    6720: {
        "repro": _r(
            "not_run",
            "fails",
            "obs-6720-r1",
            "obs-6720-r1-control",
            "obs-6720-r2",
            "obs-6720-r2-control",
        ),
        "reason": "Memo export does not exist at R1: the export path is read as a user lookup and "
        "returns 404 (obs-6720-r1).",
    },
    6434: {
        "repro": NOT_RUN,
        "reason": "R1's Home.tsx already memoizes the filter-derived createTime, so every save in "
        "a session reuses it.",
    },
    6419: {
        "repro": _r(
            "works",
            "fails",
            "obs-6419-r1-delete",
            "obs-6419-r1",
            "obs-6419-r2-delete",
            "obs-6419-r2",
        ),
    },
    6399: {"repro": _r("works", "fails", "obs-6399-r1", "obs-6399-r2")},
    6603: {
        "repro": _r(
            "works",
            "works",
            "obs-6603-r1",
            "obs-6603-r2",
            "obs-6603-26.11.1",
            "obs-6603-ctl-r2",
            "obs-6603-26.11.2",
        ),
        "broken_in": "26.11.1",
    },
}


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
    OBS_IDS = {r["id"] for r in json.loads(OBS.read_text(encoding="utf-8"))}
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
            elif src == "meta:state_reason":
                text = f"state_reason: {iss.get('state_reason')}"
            elif src.startswith("issue:"):
                other = json.loads(gh(f"repos/{REPO}/issues/{src[6:]}"))
                text, url = other["body"] or "", other["html_url"]
            elif src.startswith("release:"):
                rel = json.loads(gh(f"repos/{REPO}/releases/tags/{src[8:]}"))
                text, url = rel["body"] or "", rel["html_url"]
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
        extra = EXTRA.get(n, {})
        repro = extra.get("repro", NOT_RUN)
        for oid in repro["observation_ids"]:
            if oid not in OBS_IDS:
                raise SystemExit(f"#{n}: observation {oid} is not in observations.json")
        item["repro"] = repro
        if spec["label"] == "bug_not_regression":
            if not extra.get("reason"):
                raise SystemExit(f"#{n}: bug_not_regression needs a not_regression_reason")
            item["not_regression_reason"] = extra["reason"]
        if extra.get("broken_in"):
            item["broken_in"] = extra["broken_in"]
        items.append(item)
        print(item["id"], n, spec["label"], item["reported_against"], shipped, stable)
    OUT.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
