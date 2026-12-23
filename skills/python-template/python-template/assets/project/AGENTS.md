# AGENTS.md

Boundaries: none yet.
The package reads no store and calls no service.
Name each one here as you add it, with who writes the data it reads.

## Commands

Setup: `uv sync && uv run pre-commit install`
Check: `./check`
Full check: `./check --full`
Scheduled check: `./check --scheduled`
One test: `uv run pytest tests/unit/test_logger.py::TestSetupLogging::test_installs_json_formatter_by_default`
Run Python and tools through `uv run`, and add a dependency with `uv add`; never `pip install`, which bypasses `uv.lock`.
Mutation testing by hand: `./check --scheduled`, then `uv run mutmut results`.

## Constraints

* **Never lower `fail_under` to pass coverage:** it hides the next real fault too.
  Add the test, or ask the user.

## Traps

* uv must be 0.9.17 or later, because `exclude-newer = "7 days"` in `pyproject.toml` is a relative span.
  That setting also makes `uv add` resolve a release from the last 7 days to the one before it.
* Tests run in random order (pytest-randomly).
  Rerun a failure in the same order with `uv run pytest --randomly-seed=last`.
* `mutants/` is mutmut's copy of the tree: edit `src/`, never `mutants/`.
  It holds only `src/` and `tests/`, so a test that reads another file fails there and `./check --full` fails with it.
  Name that file in `also_copy` under `[tool.mutmut]`.
* Tests can't see your shell's environment variables (`KEPT_ENV` in `tests/conftest.py`).
  Set what the code reads with `monkeypatch.setenv`.
* A test that passes but takes over 1 second fails (`tests/conftest.py`).
  Hand the code a short timeout, or a clock the test controls.
  `@pytest.mark.slow` is for a test whose wait is the thing tested.
* `./check --full` compares with main, and on main it mutates all of `src/`. On a branch that merges into another branch, run `CHECK_BASE=<that branch> ./check --full`.
* `./check --full` runs each changed test file 20 times under CPU load.
  A failure there is a test that waits on real time or races the code.
* On macOS, a mutant mutmut reports as "segfault" is usually the system proxy lookup crashing after fork(), not the test.
  httpx, requests and urllib make that lookup; set `no_proxy` in the tests (an autouse `monkeypatch.setenv("no_proxy", "*")`) and it is skipped.

## Pointers

* `[tool.importlinter]` in `pyproject.toml` records what each module owns and which way imports may run.
  Read it before adding a module.
