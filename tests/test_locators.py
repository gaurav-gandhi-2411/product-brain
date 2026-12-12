from __future__ import annotations

from brain import locators as lc

DOC = {"type": "doc", "release": "R1", "path": "content/docs/usage/sharing.mdx",
       "heading": "Visibility levels"}  # fmt: skip
CODE = {"type": "code", "release": "R1", "path": "server/router/api/v1/memo_service.go",
        "symbol": "checkMemoReadAccess"}  # fmt: skip
APP = {"type": "app", "release": "R1", "mode": "pub", "actor": "bob", "request": "GET /x",
       "status": 200, "observed": "ok"}  # fmt: skip


def test_doc_matches_path_and_heading_slug_in_the_right_release() -> None:
    loc = lc.parse(DOC)
    assert lc.matches(loc, "doc:R1:usage/sharing.mdx#visibility-levels")
    assert lc.matches(loc, "doc:R1:usage/sharing.mdx#visibility-levels-2")  # repeated heading
    assert not lc.matches(loc, "doc:R1:usage/sharing.mdx#share-links")
    assert not lc.matches(loc, "doc:R2:usage/sharing.mdx#visibility-levels")
    assert not lc.matches(loc, "doc:R1:usage/spaces.mdx#visibility-levels")
    no_head = lc.parse({k: v for k, v in DOC.items() if k != "heading"})
    assert lc.matches(no_head, "doc:R1:usage/sharing.mdx#share-links")


def test_code_ignores_sha_and_accepts_method_receivers() -> None:
    loc = lc.parse(CODE)
    p = "code:R1:server/router/api/v1/memo_service.go"
    assert lc.matches(loc, f"{p}@5938b80#APIV1Service.checkMemoReadAccess")
    assert lc.matches(loc, f"{p}@aaaaaaa#checkMemoReadAccess")
    assert not lc.matches(loc, f"{p}@5938b80#APIV1Service.other")
    assert not lc.matches(loc, "code:R1:server/other.go@5938b80#checkMemoReadAccess")
    whole_file = lc.parse({k: v for k, v in CODE.items() if k != "symbol"})
    assert lc.matches(whole_file, f"{p}@5938b80#anything")
    assert not lc.matches(lc.parse({**CODE, "release": "R2"}), f"{p}@5938b80#checkMemoReadAccess")


def test_pr_and_issue_numbers_are_exact() -> None:
    assert lc.matches(lc.parse({"type": "pr", "number": 12}), "pr:#12")
    assert not lc.matches(lc.parse({"type": "pr", "number": 12}), "pr:#123")
    assert not lc.matches(lc.parse({"type": "pr", "number": 12}), "issue:#12")
    assert lc.matches(lc.parse({"type": "issue", "number": 7}), "issue:#7")


def test_app_locators_never_resolve_and_are_counted_apart() -> None:
    loc = lc.parse(APP)
    assert not loc.resolvable and not lc.matches(loc, "ui:R1:pub:bob:get_memo")
    locs, n_app = lc.split_gold([DOC, APP, APP])
    assert len(locs) == 1 and n_app == 2


def test_recall_is_over_resolvable_locators_only() -> None:
    got = ["doc:R1:usage/sharing.mdx#visibility-levels"]
    assert lc.locator_recall([DOC, CODE, APP], got) == 0.5
    assert lc.locator_recall([APP], got) is None
    assert lc.locator_recall([], got) is None
