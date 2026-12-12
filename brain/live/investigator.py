from __future__ import annotations

from typing import Any, Protocol

NOT_BUILT = "live investigator not built"


class Investigator(Protocol):
    """What the retrieval layer needs from a live run (built in M2c).

    Returns {"observations": [{"source_id", "text", "release"?, "confidence"?}], "error": str|None}.
    Each source_id is `live:<REL>:<run>:<n>`; retrieval stores them as kind live_observation.
    The build-time crawl is type ui and never goes through here.
    `mode` is "read" for a lookup against a running instance or "act" for a state-changing probe.
    """

    def __call__(self, goal: str, role: str, release: str, mode: str) -> dict[str, Any]: ...


class NotAvailable:
    """Stand-in until M2c lands, so the agent can plan a live route and get a clean miss."""

    def __call__(self, goal: str, role: str, release: str, mode: str) -> dict[str, Any]:
        return {"observations": [], "error": NOT_BUILT}


def investigate(goal: str, role: str, release: str, mode: str) -> dict[str, Any]:
    """Module-level entry the spec names; M2c replaces the body with the real investigator."""
    return NotAvailable()(goal, role, release, mode)
