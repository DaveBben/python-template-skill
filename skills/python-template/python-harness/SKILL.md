---
name: python-harness
description: "Use when auditing, retrofitting, or tightening an existing Python repository's verification harness—formatters, linters, strict types, import contracts, Semgrep rules, fast ./check script, pre-commit/pre-push hooks, CI, browser smoke checks, or second-model PR/push review—or when turning a recurring bug or review finding into a permanent automated check ('audit this Python repo's checks', 'add ./check to this repo', 'harden this Python harness', 'turn this bug into a Semgrep rule or check'). Not for starting a brand-new Python project (use python-template), scoping requirements, or implementing product features."
license: MIT
metadata:
  version: "3.6.2"
---
# Python harness

Give an existing Python repository a **Day-1 baseline** that runs in seconds, add hardening as the repo earns it, and turn bugs that could come back into permanent checks.

## 1. Audit the repository

Inspect `pyproject.toml`, `tests/`, `./check`, `.pre-commit-config.yaml`, `.semgrep/`, `.claude/`, `.agents/`, `.codex/`, `.opencode/`, `.pi/`, and `.github/workflows/`. Show what exists and what is missing in one short table, propose only the pieces this repository needs, and wait for a yes before editing.

## 2. Adopt in two tiers

Copy and adapt configs from `../python-template/assets/project/`, which comes with the `python-template` skill; if it isn't installed, ask the person to install it. Don't write them from scratch. In what you copy, replace `src/` with the repository's own source folders and `example_project` and `ExampleProject` with its names, in `pyproject.toml`, `./check`, `ci.yml` and `.semgrep/`.

### Tier 1: Day-1 baseline (every active Python repo)

Keep `./check` fast (**under ~10 s**) so it runs after every small step:

1. **`uv` + dev tools:** `uv` with `exclude-newer = "7 days"` and `ruff`, `mypy`, `pytest`, `pytest-randomly`, `pytest-socket`, `pytest-timeout`.
2. **Format + lint:** `ruff` format and lint (`target-version` matching `requires-python`, `src = ["src"]`).
3. **Strict types:** `mypy` with `strict = true`, `warn_unreachable = true`, and `ignore-without-code`, `redundant-expr`, `possibly-undefined`, `unused-awaitable`.
4. **Deterministic tests:** `pytest` with `--strict-markers --strict-config --disable-socket --allow-unix-socket --allow-hosts=127.0.0.1,::1`, `filterwarnings = ["error"]`, `xfail_strict = true`.
5. **Fast `./check` + universal gate:** `./check` runs `ruff format --check`, `ruff check`, `mypy`, and `pytest -x`, stopping on first failure. Wire it into git `pre-push` and CI.

### Tier 2: Hardening (add when earned)

Add these once the repo has real code, real users, or bugs that keep coming back:

1. **Full `./check` (`--full`, `--scheduled`) and `tests/conftest.py`:** Hypothesis `dev`/`ci` profiles, 1 s per-test budget, `KEPT_ENV` (hides the machine's environment variables from tests), logging restore, `pip-audit`, `gitleaks`, `diff-cover` (90% of the changed lines), 3 repeats of the changed tests, and diff-scoped `mutmut` (respects `CHECK_BASE=<branch>`, default `main`; mutates all of `src/` when on that branch or without one). On macOS, if `mutmut` segfaults with `httpx`/`requests`/`urllib`, add an autouse fixture setting `monkeypatch.setenv("no_proxy", "*")`.
2. **Architectural boundaries (`import-linter`):** exhaustive layer and independence contracts in `[tool.importlinter]` with plain-English `name` strings so violations explain the broken contract.
3. **Custom `.semgrep/` rules:** copy `.semgrepignore` and `.semgrep/` and run `uv run semgrep --config .semgrep --error --quiet --disable-nosem`.
   * **11 universal rules:** `no-noqa`, `no-type-ignore`, `no-skipped-tests`, `no-assertless-tests`, `no-mocking-the-subject`, `no-unfinished-code`, `no-wall-clock-upper-bound`, `no-suppress-in-tests`, `no-assert-in-fake`, `frozen-dataclass-mutable-field`, `logger-name-from-dunder-name`.
   * **4 project-convention rules** (skip unless centralizing exceptions/logging): `raise-project-error`, `errors-live-in-exceptions`, `no-broad-except-rewrap`, `no-logging-reconfiguration`.
4. **Hygiene & coverage:** `complexipy --no-ignore` (cognitive complexity; start the limit at the worst function's score and lower it), `vulture` (with `vulture_whitelist.py`), `deptry`, `pytest-cov` (`branch = true`, ratcheted upward—never lower `fail_under`), `hypothesis`, `zizmor --offline`.
5. **Checks for what the project touches:** a browser, a device, a database or another service. See section 3.
6. **Second-model review before push / PR:** copy `.claude/hooks/` and the hook file of each agent in use (below), and the `second-model-review` `pre-push` entry from `.pre-commit-config.yaml` so `agy` reviews each feature branch on its first push, and again before the pull request opens if it has new commits. It is skipped when `agy` is absent or `GATE_REVIEW=off`.
7. **Turn-end hook (`gate.py stop`), only when asked:** it runs `./check` when a turn ends with a changed tree, which suits unattended runs. New projects from the template have it on. In an existing repository, say that it also interrupts pauses with failing tests, and let the person choose. Keep `./check` under 10 s with it.
8. **Agent hooks:** the rules live in `.claude/hooks/` for every agent, and each agent has one file that calls them. Copy `.claude/hooks/` whole, then only the files for the agents the person uses:
   * **Claude Code:** `.claude/settings.json`
   * **Codex:** `.codex/hooks.json`, approved in `/hooks`
   * **Antigravity:** `.agents/hooks.json`
   * **OpenCode:** `.opencode/plugins/checks.js`
   * **Pi:** `.pi/extensions/checks.ts`, after `/trust`
9. **Brownfield ratchet:** lock new and touched modules to strict types and `.semgrep/` first, set `fail_under` 1 point under current coverage, and ratchet upward instead of adding `# noqa` or `# type: ignore`.

## 3. Fit the checks to the workflow

Lint, types and unit tests can all pass while the page is blank or the board won't boot. For each thing the project touches, add the check that would notice:

| Project touches | In `./check` | Slower, or needs more than the machine has |
|---|---|---|
| **Web UI** | Playwright: visible state, desktop and mobile viewports, zero console or network errors | The full browser suite: `./check --ui`, per UI slice and in CI |
| **Firmware or hardware** | Logic tests on the host against a fake port or bus, replaying bytes recorded from the real device | The firmware build in `./check --full` and CI; flash and smoke-test a connected board: `./check --device` |
| **Database** | Queries and migrations against the real engine on localhost, never SQLite in place of another engine | Migrations against a copy of production-sized data, by hand |
| **Another service's API** | A fake that replays recorded responses, errors and timeouts included | One read-only call to the real service: `./check --live` |
| **A service of its own** | Start it on localhost, hit the health route, and stop it cleanly | Build the container and do the same in it: `./check --full` and CI |
| **A library's callers** | Tests through the public names only | Build the wheel and import it in a clean environment, in CI on each Python version |
| **Data, models or notebooks** | A tiny committed sample through the whole pipeline, one training step on CPU, notebook outputs stripped | Run the notebooks with nbmake in `./check --full`; compare metrics with a recorded baseline by hand |

Place each one by what it needs:

* **Takes seconds and needs only the machine:** in `./check`, so every gate runs it. Mark a test that drives a browser, a database or another process `integration`: it may then take over a second.
* **Takes minutes:** in `./check --full`, and as its own CI job.
* **Needs a device, a credential or the network:** mark it `manual`, put it in `tests/<name>/`, and add `./check --<name>` to run `uv run pytest -m manual tests/<name>`. It fails when the device or credential is missing, never skips. No hook or CI job runs it, so put the command in `AGENTS.md` with the changes that call for it, and say in your report when you did not run it.

Then make the rest of the harness agree:

* **CI lists its own steps:** add each new one to `ci.yml`, with what it needs, such as a `services:` database or `playwright install --with-deps chromium`.
* **The network:** `--disable-socket` allows only localhost, so a `--live` test needs `@pytest.mark.enable_socket`.
* **The environment:** tests don't see the shell's variables. Add a database URL or a device path to `KEPT_ENV` in `tests/conftest.py`.
* **Other languages:** add the formatter, linter and type checker of each one, such as TypeScript, C or SQL, to `./check` and the commit hooks.
* **Libraries without type stubs:** set `ignore_missing_imports` for that one module in `[[tool.mypy.overrides]]`, never for all.
* **Large files:** `check-added-large-files` stops datasets and weights over 500 KB. Keep them outside git, with a script that fetches them.

Break the thing once on purpose and confirm the new check fails.

## 4. Compound a lesson into a permanent guardrail

When a bug or review finding could happen again:

1. **Pick the cheapest automatic layer first:**
   * **Type, schema, or DB constraint** — makes the bad state unrepresentable.
   * **Ruff, Semgrep, or `import-linter` rule** — fails automatically in `./check`.
   * **Regression test or recorded-fake edge case** — fails in `./check`.
   * **One-line rule in `AGENTS.md`** — last resort, only when no mechanical check can express it (keep `AGENTS.md` under 100 lines / 8 KB).
2. **Prove the guardrail works:** for a Semgrep rule, include a `.py` fixture beside the `.yml` rule and confirm `semgrep --test` and `./check` catch the bad pattern and pass on the fixed repo.
3. **Keep rules lean:** one check per kind of bug. Delete dead or noisy rules.
