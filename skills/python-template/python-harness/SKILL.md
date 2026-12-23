---
name: python-harness
description: "Use when auditing, retrofitting, or tightening an existing Python repository's verification harness—formatters, linters, strict types, import contracts, Semgrep rules, fast ./check script, pre-commit/pre-push hooks, CI, browser smoke checks, or second-model PR/push review—or when turning a recurring bug or review finding into a permanent automated check ('audit this Python repo's checks', 'add ./check to this repo', 'harden this Python harness', 'turn this bug into a Semgrep rule or check'). Not for starting a brand-new Python project (use python-template), scoping requirements, or implementing product features."
license: MIT
metadata:
  version: "3.4.0"
---
# Python harness

Reliable agent loops come from fast, deterministic repository checks—not longer prompts. Start an existing Python repository with a lean **Day-1 baseline** that runs in seconds, layer on hardening checks from `../python-template/assets/project/` as the repo earns them, and compound bugs into permanent guardrails.

## 1. Audit the repository

Inspect `pyproject.toml`, `tests/`, `./check`, `.pre-commit-config.yaml`, `.semgrep/`, `.claude/`, `.agents/`, `.codex/`, and `.github/workflows/`. Summarize what exists vs. what is missing in one short table, then propose only the tier and pieces this repository actually needs before editing.

## 2. Adopt in two tiers

Reference configs and assets live in `../python-template/assets/project/`—copy and adapt from there rather than inventing rules from scratch.

### Tier 1: Day-1 baseline (every active Python repo)

Keep `./check` fast (**under ~10 s**) so it runs after every small step:

1. **`uv` + dev tools:** `uv` with `exclude-newer = "7 days"` and `ruff`, `mypy`, `pytest`, `pytest-randomly`, `pytest-socket`, `pytest-timeout`.
2. **Format + lint:** `ruff` format and lint (`target-version` matching `requires-python`, `src = ["src"]`).
3. **Strict types:** `mypy` with `strict = true`, `warn_unreachable = true`, and `ignore-without-code`, `redundant-expr`, `possibly-undefined`, `unused-awaitable`.
4. **Deterministic tests:** `pytest` with `--strict-markers --strict-config --disable-socket --allow-unix-socket --allow-hosts=127.0.0.1,::1`, `filterwarnings = ["error"]`, `xfail_strict = true`.
5. **Fast `./check` + universal gate:** `./check` runs `ruff format --check`, `ruff check`, `mypy`, and `pytest -x`, stopping on first failure. Wire it into git `pre-push` and CI.

### Tier 2: Hardening (add when earned)

Add these from `../python-template/assets/project/` once the repo has real code, real users, or recurring failure classes:

1. **Full `./check` (`--full`, `--scheduled`) and `tests/conftest.py`:** Hypothesis `dev`/`ci` profiles, 1 s per-test budget, `KEPT_ENV` (hides the machine's environment variables from tests), logging restore, `pip-audit`, `gitleaks`, 20× changed-test load check, and diff-scoped `mutmut` (respects `CHECK_BASE=<branch>`, default `main`; mutates all of `src/` when on that branch or without one). On macOS, if `mutmut` segfaults with `httpx`/`requests`/`urllib`, add an autouse fixture setting `monkeypatch.setenv("no_proxy", "*")`.
2. **Architectural boundaries (`import-linter`):** exhaustive layer and independence contracts in `[tool.importlinter]` with plain-English `name` strings so violations explain the broken contract.
3. **Custom `.semgrep/` rules:** copy `.semgrepignore` and `.semgrep/` and run `uv run semgrep --config .semgrep --error --quiet --disable-nosem`.
   * **9 universal rules:** `no-noqa`, `no-type-ignore`, `no-skipped-tests`, `no-assertless-tests`, `no-wall-clock-upper-bound`, `no-suppress-in-tests`, `no-assert-in-fake`, `frozen-dataclass-mutable-field`, `logger-name-from-dunder-name`.
   * **4 project-convention rules** (skip unless centralizing exceptions/logging): `raise-project-error`, `errors-live-in-exceptions`, `no-broad-except-rewrap`, `no-logging-reconfiguration`.
4. **Hygiene & coverage:** `vulture` (with `vulture_whitelist.py`), `deptry`, `pytest-cov` (`branch = true`, ratcheted upward—never lower `fail_under`), `hypothesis`, `zizmor --offline`.
5. **Web UI browser checks (`./check --ui` or fast Playwright test):** for web UIs, run Playwright asserting visible state, desktop + mobile viewports, and zero console/network errors. If it takes under a few seconds, run it in CI and `./check` so UI regressions cannot hide behind `-m "not slow"`; if heavier, wire `./check --ui` per UI slice and in CI.
6. **Second-model review before push / PR:** copy `.claude/hooks/gate.py`, `.agents/hooks.json`, `.codex/hooks.json`, and the `second-model-review` `pre-push` entry from `.pre-commit-config.yaml` so `agy` reviews each feature branch on its first push, and again before the PR/MR opens if it has new commits (cross-harness, fails open if `agy` is absent or `GATE_REVIEW=off`).
7. **Opt-in Stop hook (unattended runs only):** do not enable turn-end Stop hooks by default during interactive pairing—they interrupt Q&A, design chats, and intentional red-test pauses. When requested for hands-off runs, guard against unchanged trees and retry loops (`stop_hook_active`) and run only fast `<10 s` `./check`.
8. **Brownfield ratchet:** lock new and touched modules to strict types and `.semgrep/` first, set `fail_under` 1 point under current coverage, and ratchet upward instead of adding `# noqa` or `# type: ignore`.

## 3. Compound a lesson into a permanent guardrail

When a bug escape or review finding exposes a repeatable failure class:

1. **Pick the cheapest automatic layer first:**
   * **Type, schema, or DB constraint** — makes the bad state unrepresentable.
   * **Ruff, Semgrep, or `import-linter` rule** — fails automatically in `./check`.
   * **Regression test or recorded-fake edge case** — fails in `./check`.
   * **One-line rule in `AGENTS.md`** — last resort, only when no mechanical check can express it (keep `AGENTS.md` under 100 lines / 8 KB).
2. **Prove the guardrail works:** for a Semgrep rule, include a `.py` fixture beside the `.yml` rule and confirm `semgrep --test` and `./check` catch the bad pattern and pass on the fixed repo.
3. **Keep rules lean:** one focused check per failure class; delete dead or noisy rules.
