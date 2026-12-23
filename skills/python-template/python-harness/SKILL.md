---
name: python-harness
description: "Use when auditing, retrofitting, or tightening an existing Python repository's verification harness—formatters, linters, strict types, import contracts, Semgrep rules, fast ./check script, pre-commit/pre-push hooks, CI, browser smoke checks, or second-model PR/push review—or when turning a recurring bug or review finding into a permanent automated check ('audit this Python repo's checks', 'add ./check to this repo', 'harden this Python harness', 'turn this bug into a Semgrep rule or check'). Not for starting a brand-new Python project (use python-template), scoping requirements, or implementing product features."
license: MIT
metadata:
  version: "3.4.1"
---
# Python harness

Give an existing Python repository a **Day-1 baseline** that runs in seconds, add hardening as the repo earns it, and turn bugs that could come back into permanent checks.

## 1. Audit the repository

Inspect `pyproject.toml`, `tests/`, `./check`, `.pre-commit-config.yaml`, `.semgrep/`, `.claude/`, `.agents/`, `.codex/`, and `.github/workflows/`. Show what exists and what is missing in one short table, propose only the pieces this repository needs, and wait for a yes before editing.

## 2. Adopt in two tiers

Copy and adapt configs from `../python-template/assets/project/`. Don't write them from scratch.

### Tier 1: Day-1 baseline (every active Python repo)

Keep `./check` fast (**under ~10 s**) so it runs after every small step:

1. **`uv` + dev tools:** `uv` with `exclude-newer = "7 days"` and `ruff`, `mypy`, `pytest`, `pytest-randomly`, `pytest-socket`, `pytest-timeout`.
2. **Format + lint:** `ruff` format and lint (`target-version` matching `requires-python`, `src = ["src"]`).
3. **Strict types:** `mypy` with `strict = true`, `warn_unreachable = true`, and `ignore-without-code`, `redundant-expr`, `possibly-undefined`, `unused-awaitable`.
4. **Deterministic tests:** `pytest` with `--strict-markers --strict-config --disable-socket --allow-unix-socket --allow-hosts=127.0.0.1,::1`, `filterwarnings = ["error"]`, `xfail_strict = true`.
5. **Fast `./check` + universal gate:** `./check` runs `ruff format --check`, `ruff check`, `mypy`, and `pytest -x`, stopping on first failure. Wire it into git `pre-push` and CI.

### Tier 2: Hardening (add when earned)

Add these once the repo has real code, real users, or bugs that keep coming back:

1. **Full `./check` (`--full`, `--scheduled`) and `tests/conftest.py`:** Hypothesis `dev`/`ci` profiles, 1 s per-test budget, `KEPT_ENV` (hides the machine's environment variables from tests), logging restore, `pip-audit`, `gitleaks`, 20× changed-test load check, and diff-scoped `mutmut` (respects `CHECK_BASE=<branch>`, default `main`; mutates all of `src/` when on that branch or without one). On macOS, if `mutmut` segfaults with `httpx`/`requests`/`urllib`, add an autouse fixture setting `monkeypatch.setenv("no_proxy", "*")`.
2. **Architectural boundaries (`import-linter`):** exhaustive layer and independence contracts in `[tool.importlinter]` with plain-English `name` strings so violations explain the broken contract.
3. **Custom `.semgrep/` rules:** copy `.semgrepignore` and `.semgrep/` and run `uv run semgrep --config .semgrep --error --quiet --disable-nosem`.
   * **9 universal rules:** `no-noqa`, `no-type-ignore`, `no-skipped-tests`, `no-assertless-tests`, `no-wall-clock-upper-bound`, `no-suppress-in-tests`, `no-assert-in-fake`, `frozen-dataclass-mutable-field`, `logger-name-from-dunder-name`.
   * **4 project-convention rules** (skip unless centralizing exceptions/logging): `raise-project-error`, `errors-live-in-exceptions`, `no-broad-except-rewrap`, `no-logging-reconfiguration`.
4. **Hygiene & coverage:** `vulture` (with `vulture_whitelist.py`), `deptry`, `pytest-cov` (`branch = true`, ratcheted upward—never lower `fail_under`), `hypothesis`, `zizmor --offline`.
5. **Browser checks for a web UI:** a Playwright test of visible state, desktop and mobile viewports, and zero console or network errors. If it takes a few seconds, run it in `./check` and CI, so UI regressions can't hide behind `-m "not slow"`. If it is slower, put it behind `./check --ui` and run that per UI slice and in CI.
6. **Second-model review before push / PR:** copy `.claude/hooks/gate.py`, `.agents/hooks.json`, `.codex/hooks.json`, and the `second-model-review` `pre-push` entry from `.pre-commit-config.yaml` so `agy` reviews each feature branch on its first push, and again before the pull request opens if it has new commits. It is skipped when `agy` is absent or `GATE_REVIEW=off`.
7. **Turn-end hook (`gate.py stop` in `.claude/settings.json`), only when asked:** it runs `./check` when a turn ends with a changed tree, which suits unattended runs. New projects from the template have it on. In an existing repository, say that it also interrupts pauses with failing tests, and let the person choose. Keep `./check` under 10 s with it.
8. **Brownfield ratchet:** lock new and touched modules to strict types and `.semgrep/` first, set `fail_under` 1 point under current coverage, and ratchet upward instead of adding `# noqa` or `# type: ignore`.

## 3. Compound a lesson into a permanent guardrail

When a bug or review finding could happen again:

1. **Pick the cheapest automatic layer first:**
   * **Type, schema, or DB constraint** — makes the bad state unrepresentable.
   * **Ruff, Semgrep, or `import-linter` rule** — fails automatically in `./check`.
   * **Regression test or recorded-fake edge case** — fails in `./check`.
   * **One-line rule in `AGENTS.md`** — last resort, only when no mechanical check can express it (keep `AGENTS.md` under 100 lines / 8 KB).
2. **Prove the guardrail works:** for a Semgrep rule, include a `.py` fixture beside the `.yml` rule and confirm `semgrep --test` and `./check` catch the bad pattern and pass on the fixed repo.
3. **Keep rules lean:** one check per kind of bug. Delete dead or noisy rules.
