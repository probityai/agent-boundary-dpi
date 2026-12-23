# CI and records

Owner: Bilgin.

**The piece.** One signed record per run, and CI that re-checks every record offline.

**What runs today.** [`ci.yml`](../.github/workflows/ci.yml) has three jobs:

| job | what it proves |
| --- | --- |
| `test` | `uv.lock` matches `pyproject.toml`, the tests pass on the locked set, the README stays one screen |
| `records` | the example record gets its expected verdict, offline, through the [agent-evidence-vectors](https://github.com/probityai/agent-evidence-vectors) Action |
| `ci-ok` | the one status branch protection requires |

The Action compares allow or deny. The tests also compare the reason. With only an allowed case, the `records` job on its own would pass a verifier that allows everything; the tests catch that, and the first denied case closes it.

**First step.** Read the [record format](../record/README.md) and its schema, and open a pull request for what is missing.

**Issue.** [#6](https://github.com/probityai/agent-boundary-dpi/issues/6)
