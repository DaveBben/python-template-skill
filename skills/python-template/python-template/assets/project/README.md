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
./check         # format, lint, complexity, types, import contracts, semgrep, dead code, deptry, zizmor, tests with the coverage floor
./check --full  # ./check, then pip-audit (reported, not gated), gitleaks over the branch, 90% coverage of the changed lines, the changed test files 3 more times to catch flaky ones, and mutmut over the functions changed since main, or all of src/ when on main (survivors listed, not gated)
./check --scheduled  # mutmut over all of src/, for CI's schedule; fails only when mutmut cannot run
```

They also run on their own, in Claude Code, Codex, Antigravity, OpenCode (1.18.29 or later) and Pi.
Codex runs them once you approve them in `/hooks`, and Pi once you run `/trust`.

* **Before a shell command:** `.claude/hooks/guard.py` refuses `pip install`, a blanket `git add`, skipped git hooks, and a package that is unknown or brand new on PyPI.
* **After an edit:** `.claude/hooks/post-edit.sh` runs ruff on the file, or checks `pyproject.toml` against `uv.lock`.
* **When a turn ends, or a Claude Code subagent that edited files:** `.claude/hooks/gate.py` runs `./check` when the tree changed.
* **Before a pull or merge request opens:** `gate.py pr` runs `./check --full`, comparing with the branch the request merges into.
  By hand, for a branch that merges into a branch other than main: `CHECK_BASE=feature/x ./check --full`.
* **A second model's review, when `agy` is installed:** runs on a feature branch's first `git push` (`gate.py review`, a `pre-push` hook that skips `main`/`master`), and again after `./check --full` passes before a PR/MR opens (`gate.py pr`), unless the branch has no new commits since the last review. That is at most two reviews per branch. Findings block once so you or the agent can check and fix what holds.
  This sends the diff, and any file `agy` reads, to that tool's service. It can read the repository, but not write to it or run commands.
  To skip it, set `GATE_REVIEW=off` in your shell. `GATE_REVIEW_MODEL` picks another model.
* **On commit and push, once `uv run pre-commit install` has run in this clone:** pre-commit runs the fast checks, typos, and gitleaks on commit, and `./check` and the branch-only second-model review on push.
  A push is refused while `src/`, `tests/`, `pyproject.toml` or `uv.lock` has uncommitted changes.
  A push to main runs `./check --full` instead, over what the remote does not have yet.
* **In CI:** `.github/workflows/ci.yml` runs the lint and test jobs on each pull request, each push to main and every Monday, when it also runs `./check --scheduled`.
