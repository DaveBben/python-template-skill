# python-template

2 skills. `python-template` starts a kept Python project with every check wired; `python-harness` audits/hardens existing Python repos and compounds bugs into permanent checks.

## What runs in a session

- **The `python-template` skill:** loads when you ask for a new Python project that is not throwaway, such as "start a new Python CLI called acme_tools". It asks, in one message, for the import name, the directory, a one-sentence description, what the project touches (a web UI, hardware, a database, an API, data), the copyright holder, and which container and editor files to keep. Then `scripts/new_project.py` builds the project in a temporary directory, locks and syncs with uv, installs pre-commit, and is done when `./check` passes.
- **The `python-harness` skill:** loads when auditing or tightening checks on an existing Python repository, adding Playwright browser checks, or turning a recurring bug into a permanent type, Semgrep, `import-linter`, or regression-test guardrail.
- **No hooks of its own:** the hooks ship inside each new project for Claude Code, Codex, Antigravity, OpenCode and Pi, along with `.pre-commit-config.yaml`.

A one-off script, a spike or a throwaway notebook skips the skill.
