# example-project

<!-- What it does and who it is for, in 1 to 3 sentences. -->

## Set up once

You need uv 0.9.17 or later, because `pyproject.toml` sets `exclude-newer = "7 days"`, a relative span that older uv rejects.
Check with `uv --version`, and update with `uv self update` or your package manager.

```bash
uv sync
uv run pre-commit install
```

`./check --full` also needs [gitleaks](https://github.com/gitleaks/gitleaks) on the `PATH`, such as from `brew install gitleaks`.

## Run it

```bash
uv run example-project
```

## Run the checks

```bash
./check         # format, lint, types, import contracts, semgrep, dead code, deptry, zizmor, tests with the coverage floor
./check --full  # ./check, then pip-audit (reported, not gated), gitleaks over the branch, the changed test files 20 times under CPU load, and mutmut over the modules changed since main, or all of src/ when on main (survivors listed, not gated)
./check --scheduled  # mutmut over all of src/, for CI's schedule; fails only when mutmut cannot run
```

They also run on their own:

* **Claude Code turn end:** `.claude/hooks/gate.py` runs `./check` when the tree changed.
* **When a subagent finishes:** the same, in each repository holding a file the subagent edited, so a subagent working in its own worktree is checked there.
* **Before a pull or merge request opens:** `.claude/hooks/gate.py pr` runs `./check --full`, comparing with the branch the request merges into, and is wired for Claude Code (`.claude/settings.json`), Antigravity (`.agents/hooks.json`), and Codex (`.codex/hooks.json`).
  By hand, for a branch that merges into a branch other than main: `CHECK_BASE=feature/x ./check --full`.
* **A second model's review, when `agy` is installed:** runs on a feature branch's first `git push` (`gate.py review`, a `pre-push` hook that skips `main`/`master`), and again after `./check --full` passes before a PR/MR opens (`gate.py pr`), unless the branch has no new commits since the last review. That is at most two reviews per branch. Findings block once so you or the agent can check and fix what holds.
  This sends the diff, and any file `agy` reads, to that tool's service. To skip it, set `GATE_REVIEW=off` in your shell or under `env` in `.claude/settings.json`.
* **On commit and push:** pre-commit runs the fast checks, typos, and gitleaks on commit, and mypy, semgrep, pytest, and the branch-only second-model review on push.
* **In CI:** `.github/workflows/ci.yml` runs the lint and test jobs on each pull request and each push to main.
