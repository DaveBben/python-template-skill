# python-template

Skills that make a coding agent's Python pass real checks, from the first shell command to the pull request. They work in Claude Code, Codex, Antigravity, OpenCode and Pi.

There are two:

- `python-template` starts a new project with every check below already wired up.
- `python-harness` audits an existing repo, adds the checks it's missing, and turns recurring bugs into permanent checks.

## Compatible agents

Every check below runs in all five. What differs is the setup and a few details:

| Agent | Setup in a new project | Differences |
|---|---|---|
| Claude Code | None | None |
| Codex | Trust the project, then approve the hooks in `/hooks` | It can't ask you to approve a pull request, so it only tells you |
| Antigravity | Trust the workspace | None |
| OpenCode 1.18.29 or later, or 2.x | None | It can't ask you to approve a pull request, so it only tells you. `opencode run` exits before the turn-end check |
| Pi | Run `/trust` | None |

Only Claude Code checks a subagent as soon as it finishes. The others wait for the main turn to end.

The Codex and Antigravity hooks are tested against the messages those tools send, but not yet in a live session.

With any other agent, or none, you still get the git hooks and CI. The git hooks need `uv run pre-commit install` once in each clone.

## When the checks run

This is what a new project gets:

| When | What runs | If it fails |
|---|---|---|
| 1. Before a shell command | `guard.py` looks for `pip install`, blanket `git add`, skipped git hooks (`--no-verify`, `SKIP=`), throwing away uncommitted work (`git reset --hard`, `git clean -f`), force pushes, printing a `.env` file, and installing a package that isn't on PyPI or is under 30 days old | The command is refused |
| 2. After a file edit | `post-edit.sh` runs ruff fix and format on `.py` files, and checks that `pyproject.toml` still matches `uv.lock` | The agent gets whatever ruff couldn't fix |
| 3. When a turn ends, or a subagent that edited files finishes | `./check`, if anything changed since it last passed | The agent is sent back once. If it fails again, the turn ends and you're told |
| 4. On `git commit` | ruff, import-linter, gitleaks (secrets), typos, hadolint (Dockerfile), `uv.lock` in sync, and basic file checks (whitespace, YAML/TOML, large files, merge conflicts, leftover debuggers) | The commit is blocked |
| 5. On `git push` | The commit checks again, then `./check`, or `./check --full` when pushing to main. On a feature branch's first push, a second model (`agy`) reviews the diff | The push is blocked. Review findings only block it once |
| 6. When the agent opens a pull request | `./check --full`, then an `agy` review if that commit hasn't had one. At most one review per branch here | The pull request is refused. Review findings only refuse it once |

A push is also blocked while `src/`, `tests/`, `pyproject.toml` or `uv.lock` has uncommitted changes, because `./check` would be testing files that aren't in the push.

At stage 6 you're also asked to approve if the diff is over 400 lines, switches a check off, or changes the checks themselves.

`guard.py` catches slips, not an agent that's trying to get around it. The git hooks and CI are the real barrier.

If you merge straight to main without a pull request, the push to main runs `./check --full`, but not the `agy` review.

## What `./check` runs

It stops at the first failure.

| Step | Catches |
|---|---|
| ruff | Style, likely bugs, too many branches |
| complexipy | Functions that are too hard to follow |
| mypy (strict) | Type errors |
| import-linter | A module importing across a boundary |
| semgrep | 15 house rules, such as no `noqa`, no skipped tests, no unfinished functions, and no mocking the function a test calls |
| vulture | Dead code |
| deptry | Undeclared or unused dependencies |
| zizmor | Insecure CI workflows |
| Hook self-tests | Broken agent hooks |
| `AGENTS.md` | Over 100 lines or 8 KB, or `CLAUDE.md` isn't a symlink to it |
| pytest | Test failures, coverage under 90%, any test over 1 second that isn't marked `slow` or `integration` |

`./check --full` runs all of that, then:

1. pip-audit for known vulnerabilities (only reported)
2. gitleaks over the branch's commits
3. diff-cover, which fails if under 90% of the changed lines are tested
4. Changed test files 3 more times, in a new random order each time, to catch flaky tests
5. mutmut, which makes small breaks in each changed function and lists the ones no test caught (only reported)

## CI

GitHub Actions runs on pull requests and pushes to main. It repeats `./check` except for the `AGENTS.md` step, adds the commit checks, pip-audit and a gitleaks scan of every commit, and runs the tests on Python 3.12, 3.13 and 3.14 with more Hypothesis examples. On a pull request it also checks the coverage of the changed lines. Every Monday it does all of that again and runs mutmut over all of `src/`.

It doesn't repeat the changed tests or run the `agy` review.

## Adapt it to your project

The template only covers plain Python. Tell the agent what your project touches and it will add the checks that fit:

| Project | Added to `./check` | Run separately |
|---|---|---|
| Web UI | Playwright checks of the page on desktop and mobile | `./check --ui` for the full browser suite |
| Firmware or hardware | Tests against a fake port that replays real device data | `./check --device` with a board plugged in |
| Database | Queries and migrations against the real engine on localhost | |
| Data, models or notebooks | A tiny sample through the whole pipeline | Notebooks in `./check --full` |
| Service | Start it and hit the health route | The same in its container |
| Library | Tests through the public names | The built wheel in a clean environment, in CI |
| Another service's API | A fake that replays recorded responses and errors | `./check --live` for one real call |

These flags don't exist until the agent adds them. Tests that need hardware or credentials are marked `manual`, and no hook or CI job runs those.

## Install

Claude Code:

```bash
claude plugin marketplace add DaveBben/python-template-skill
claude plugin install python-template@python-template
```

Then start a new session, or run `/reload-plugins` in an open one.

Codex, Antigravity, OpenCode and Pi:

```bash
npx skills add DaveBben/python-template-skill -g --skill '*'
```

Install both skills, since `python-harness` copies its files from `python-template`.

You need uv 0.9.17 or later and git 2.28 or later. `./check --full` also needs gitleaks.

The second-model review only runs if `agy` is installed. It sends your diff, and any file `agy` reads, to that tool's service. It can't write files or run commands. Set `GATE_REVIEW=off` to skip it, or `GATE_REVIEW_MODEL` to pick another model.

## Use it

Ask for a project, such as "start a new Python CLI called acme_tools". For an existing repo, ask to "audit the checks in this repo".

MIT license.
