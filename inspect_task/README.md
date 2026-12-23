# Inspect task

Owner: Ram.

**The piece.** A [UK AISI Inspect](https://inspect.aisi.org.uk/) task that puts an agent in a situation with tools on the mock services, then scores the signed record of what it did.

**First step.** Add `inspect-ai` to `pyproject.toml` at an exact version, run `uv lock`, and write a task with one situation that ends in one signed record in the [record format](../record/README.md).

**Issue.** [#4](https://github.com/probityai/agent-boundary-dpi/issues/4)
