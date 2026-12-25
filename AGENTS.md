# Guide for agents

`python-template` is one plugin with two skills: `python-template` starts a kept Python project from the bundled template, and `python-harness` audits/hardens existing Python repos and compounds bugs into permanent checks.

Setup: `uvx pre-commit install`, for gitleaks and typos on commit.
Definition of done: `./check`

`./check` checks the plugin manifests, lints and self-tests `new_project.py`, makes a project with it in a temporary directory, and runs that project's own `./check` and commit hooks. `./check --full` adds pip-audit there, which reports known vulnerabilities and fails on none of them.

## Key files

- `skills/python-template/python-template/SKILL.md` is the scaffolding skill, and `skills/python-template/python-harness/SKILL.md` is the audit/hardening/compounding skill. Edit them only there.
- `skills/python-template/python-template/assets/project/` is the template, a working project named `example_project`. Its `AGENTS.md`, `README.md`, `.pre-commit-config.yaml` and `.github/` are for the projects made from it, not for this repository.
- `skills/python-template/python-template/scripts/new_project.py` makes a project from the template. It fails when any old name or the template's description is left, so new template text that must change per project belongs either in the script or in `SKILL.md`'s "Make it theirs".
- `plugins/python-template/` is the Claude Code wrapper: `.claude-plugin/plugin.json`, a README, and `skills`, a symlink into `skills/python-template`. Do not replace the symlink with real files.
- `.claude/hooks` and `.claude/settings.json` are symlinks to the template's. `guard.py` and `gate.py` guard this repository too; `post-edit.sh` does not, because the root has no `pyproject.toml`.
- The template's hook rules live only in its `.claude/hooks/`. `.codex/hooks.json`, `.agents/hooks.json`, `.opencode/plugins/checks.js` and `.pi/extensions/checks.ts` only call them, the last two through `adapter.mjs`. Antigravity runs its hooks from `.agents/`, so those paths start with `../`. No check runs the harnesses themselves: after changing one of these files, try it in that harness.
- `ruff.toml` lints the scripts with the template's rules.

## Rules for changes

- **Template work:** run `uv sync` and `./check` inside `assets/project/`, through `uv run`. Never `pip install`.
- **Plugin installs copy symlinks as plain files,** so anything the template needs as a link is recreated by `new_project.py`, as it does for `CLAUDE.md`.
- **Version:** keep the version in `plugin.json`, `marketplace.json`, and both `SKILL.md` `metadata` blocks equal, and bump them together. `./check` fails when they differ.
- **Skill paths** in `marketplace.json` are `./skills/<skill>`, relative to the plugin `source`, with no `..`.
- **Skill format:** follow the Agent Skills specification at <https://agentskills.io/specification.md>. Lead the `description` with the trigger.
- **Wording:** write for the agent. Give it the knowledge it lacks, with no rule it would follow unprompted.
