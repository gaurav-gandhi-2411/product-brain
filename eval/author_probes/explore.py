"""Ad hoc exploration helper: python explore.py <release> <mode> <actor> <METHOD> <path> [json].

Used while authoring to look at one request at a time; output is masked and trimmed.
"""

from __future__ import annotations

import json
import sys

from common import LOCAL_TEST_PASSWORD, MASK, PORTS, Client, excerpt, sign_in  # noqa: F401


def main() -> None:
    rel, mode, actor, method, path = sys.argv[1:6]
    body = json.loads(sys.argv[6]) if len(sys.argv) > 6 else None
    base = f"http://localhost:{PORTS[(rel, mode)]}"
    cli = Client(base) if actor == "anon" else sign_in(base, actor)
    status, resp, hdrs = cli.call(method, path, body)
    print(status, excerpt(resp, 1500))
    if "Content-Type" in hdrs:
        print("ct:", hdrs["Content-Type"])


if __name__ == "__main__":
    main()
