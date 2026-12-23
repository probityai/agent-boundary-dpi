# How we work

## A daily line

Post one line in the team channel each working day:

```text
done: <what landed> / next: <what you do next> / blocked: <on what, or nothing>
```

## Small pull requests

- Push a branch to this repository, not a fork, so CI runs without waiting for approval.
- One change per pull request, small enough to review in fifteen minutes.
- One review and a green `ci-ok` to merge.
- Change behaviour and its case together. A new check comes with a case it denies and a near-miss it allows.

## One record per run

Every run writes one signed record in the [record format](record/README.md). When a run changes what you believe, attach its record to the pull request or issue. A result with no record does not count.

## Synthetic data only

No real names, account numbers, identity numbers or documents. Nothing from an employer: no code, logs, data or incident details. You may bring a failure pattern, rebuilt from scratch with invented values.

No API keys or tokens in the repository.

## Before you push

```sh
uv sync --locked
uv run pytest
uv run python scripts/readme-lint.py README.md
```
