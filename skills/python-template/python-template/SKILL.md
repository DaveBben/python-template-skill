---
name: python-template
description: "Use first, before creating any file, whenever a new Python project is to be started that will be kept, not thrown away: an app, a CLI, a service or a library, such as 'start a new Python project for X', 'scaffold a Python CLI', 'set up a repo for my Python tool', 'create a package called acme_tools' or 'new uv project for the scraper'. Not for a one-off script, a spike or a throwaway notebook. Creates the project from a uv src-layout template with its checks, agent hooks, pre-commit and CI already wired."
license: MIT
compatibility: Requires uv 0.9.17 or later and git 2.28 or later.
metadata:
  version: "3.6.1"
---
# Python template

`assets/project/` is a working src-layout package named `example_project`. Every check is already wired behind `./check`, along with agent hooks, a second-model review before a push or pull request, pre-commit, and CI. Never scaffold a project by hand when this applies. For an existing Python repository, use `python-harness`.

## Ask once

Ask in one message, with your suggestion for each, inferred from what the person already said:

* **Import name:** a lowercase identifier such as `acme_tools`. The distribution name `acme-tools` and the base exception `AcmeToolsError` follow from it.
* **Directory:** where the project goes; it must not exist yet or be empty, and not be inside another repository, where hooks and CI never run. For a subproject, use `python-harness` on that repository.
* **What it does,** in one sentence.
* **Copyright holder** for the MIT `LICENSE`, and whether MIT is the license they want. The year is this year.
* **What it touches:** a web UI, firmware or hardware, a database, another service's API, data or models, or none of them. Also whether it is an application, a service or a library. It decides which checks to add.
* **Container and editor files:** keep or drop the `Dockerfile`, `docker-compose.yml` and `.dockerignore`, the `.devcontainer/`, and `.vscode/`.

## Create it

```bash
uv run <this skill>/scripts/new_project.py <directory> <import_name> "<what it does>" "<copyright holder>"
```

The script renames the package, fills in the sentence, the holder and the year, and runs `git init -b main`. It refuses a directory that is not empty and a name that would break the project, such as one that shadows a standard-library module. Run it with `uv run`, which supplies the Python 3.12 it needs. Then, in the new directory:

```bash
uv lock && uv sync
uv run ruff check --fix . && uv run ruff format .
uv run pre-commit install
```

## Make it theirs

* **Checks for what it touches:** the template covers plain Python only. Follow "Fit the checks to the workflow" in `../python-harness/SKILL.md`. Add each check with the first code that needs it, not before; until then, list it in `AGENTS.md` as missing.
* **Another license:** replace `LICENSE` and change `license` in `pyproject.toml`.
* **`AGENTS.md`:** leave `Boundaries: none yet.` until the project reads a store or calls a service; then name each one with who writes the data it reads. `CLAUDE.md` is a symlink to it, and `./check` fails if it becomes a copy.
* **Dropped Docker files:** also remove the `docker` entry from `.github/dependabot.yml`.
* **No CLI** (a library, or a service started another way): remove `[project.scripts]`, `src/<name>/__main__.py`, its test in `tests/unit/test_<name>.py`, its ruff per-file ignore, `__main__` from the import-linter layers, and the "Run it" section of `README.md`. Kept container and editor files also name it: the `Dockerfile` `ENTRYPOINT`, the comment atop `docker-compose.yml`, and the module in `.vscode/launch.json`.
* **A library** also leaves logging to the application: remove `logger.py`, `tests/unit/test_logger.py`, `logger` from the layers, and the "leaf modules are independent" contract. Its layers are then its own modules, with `exceptions` last. When callers expect `ValueError` or `TypeError` for a bad argument, remove `.semgrep/raise-project-error.yml`.
* **Not on GitHub:** remove `.github/` and have that host's CI run `./check`.
* **The Python floor** is set in 3 places that move together: `requires-python`, ruff's `target-version` and the lowest entry of the CI test matrix. The dev version, in `.python-version`, both `FROM` lines of the `Dockerfile` and the `.devcontainer/devcontainer.json` image, must stay at or above it.

## Done

* **Done is `./check` passing in the new directory.** Report its result and what you did not run, such as `./check --full`, which needs gitleaks on the `PATH`.
* **Get the hooks loaded** before any feature work. A session that began before the project existed has none, so tell the person what theirs needs:
  * **Claude Code:** restart in the new directory.
  * **Codex:** start in the new directory, trust the project, and approve the hooks in `/hooks`. Codex skips them until then, and again after each change to them.
  * **Pi:** start in the new directory and run `/trust`.
  * **OpenCode** (1.18.29 or later) **and Antigravity:** start in the new directory, and trust it if asked.
* **Offer a first commit** that names each top-level path, since a blanket `git add .` is blocked.
* **Offer to create a GitHub repository.** The person must confirm, because it publishes the code.
