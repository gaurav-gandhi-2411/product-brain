# product-brain

A release-aware knowledge layer for a web product. It reads the docs, the UI, the code, the tests and the issue tracker of one product, keeps what it learned in a single SQLite file, and answers questions about it with evidence and a release number. The product I picked is [Memos](https://github.com/usememos/memos), and the slice is memo visibility and sharing.

Built with Claude Code as a pair; design decisions, scoping and evaluation design are mine.

Status: work in progress. Quickstart, results and the design doc land with the later milestones. The choices made so far are in [docs/decisions.md](docs/decisions.md).
