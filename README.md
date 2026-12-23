# python-template

A plugin with two skills for Python verification harnesses: `python-template` (scaffolding new projects) and `python-harness` (auditing/hardening existing repos and compounding bugs into permanent checks).

## What you get

A new project with:

- **One check command:** `./check` runs ruff, mypy, import-linter, semgrep rules, vulture, deptry, zizmor and the tests with a coverage floor. `./check --full` adds pip-audit, gitleaks and mutmut over the modules changed since main, or all of `src/` when on main.
- **Cross-harness & git hooks:** `.claude/hooks/gate.py pr` runs `./check --full` and a review from a second model (`agy`) before a pull or merge request opens (wired for Claude Code in `.claude/settings.json`, Antigravity in `.agents/hooks.json`, and Codex in `.codex/hooks.json`). The same review also runs on a branch's first push, as a git `pre-push` hook in `.pre-commit-config.yaml` (skipping `main`/`master`). Each runs once per branch, so an early push doesn't use up the pull request's review. Claude Code also runs `./check` at turn end and subagent end, and blocks `pip install`, blanket `git add`, skipped git hooks, and unknown or brand-new PyPI packages.
- **pre-commit and CI:** fast checks, typos and gitleaks on commit, the slow checks plus the branch-only second-model review on push, and a GitHub Actions workflow with a Python version matrix.
- **`python-harness` skill:** audit an existing Python repo, adopt Tier 1 (Day-1 `<10 s` `./check`) or Tier 2 (hardening, Playwright UI checks, `.semgrep/` rules, `import-linter`, `mutmut`, second-model review), and compound recurring bugs into permanent checks.
- **An `AGENTS.md`** with the commands, constraints and traps an agent needs, and `CLAUDE.md` as its symlink.

## Install

```bash
claude plugin marketplace add DaveBben/python-template-skill
claude plugin install python-template@python-template
```

Then start a new session, or run `/reload-plugins` in one that's open. Other agents: `npx skills add DaveBben/python-template-skill --all`.

## How to use it

Ask for the project, such as "start a new Python CLI called acme_tools". The agent asks, all in one message, for the import name, the directory, a one-sentence description, and which container and editor files to keep. Then it creates the project and runs `./check` there.

You need uv 0.9.17 or later and git 2.28 or later, and gitleaks for a project's `./check --full`.

MIT license.
