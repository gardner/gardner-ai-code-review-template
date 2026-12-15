# Manual review

Use the shared `gardner-review` skill for the review procedure. Read this
project's [review checks](../REVIEW.md), [data handling rules](../SECURITY.md)
and [agent instructions](../AGENTS.md) first. Use approved models and
accounts. Keep reviewers independent and investigate related defects.

From a trusted checkout with a fresh target, use the exact revisions printed
by CI. For example, substitute the actual PR target for `origin/main`.

```sh
python3 ~/.agents/skills/gardner-review/scripts/review_packet.py pair --base origin/main --head HEAD
```

The [skill and installation guide](https://github.com/gardner/gardner-ai-code-review-template)
are maintained centrally. The skill's coordination guide covers alternative
clients, optional quota checks, OpenCodeReview and focused repairs. Document
project-specific requirements here. Keep model credentials and inference out
of CI. A successful repository check covers automated checks only.
