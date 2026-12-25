#!/usr/bin/env python3
"""Before a shell command: refuses the ones an agent must never run here.

Usage: guard.py (reads the hook's JSON on stdin) | guard.py --self-test

Wired for Claude Code, Codex, Antigravity, OpenCode and Pi; see tool_call().

Refused:
  pip install, python -m pip install, uv pip install: they bypass uv.lock.
  git add -A / --all / . / :/ / *: a blanket add sweeps in scratch files and secrets.
  git commit --no-verify / -n, git push --no-verify, SKIP=<hook> before a
  command, setting core.hooksPath, and pre-commit uninstall: each skips the
  pre-commit hooks.
  git reset --hard, git clean -f, git checkout or restore of the whole tree:
  they throw away uncommitted work. git push --force: it throws away others'.
  cat, grep and the like on a .env file: the secrets land in the transcript.
  uv add, uvx, uv tool install or uv run --with of a package PyPI does not have,
  or whose first release is under NEW_PACKAGE_DAYS old: a guard against
  slopsquatting, where an agent installs a hallucinated name that an attacker
  has registered.

Exit 2 blocks the command and shows the agent the reason on stderr; Antigravity
wants a JSON answer instead. Unreadable input exits 0, and so does a PyPI lookup
that fails, so a broken hook or network never blocks unrelated work.

It catches slips, not an agent set on getting around it: a script file, a
variable or an alias can hide any command. The git hooks and CI are the barrier.

The command is split the way a shell splits it (quotes kept whole; `;`, `&&`,
`|` and newlines end each simple command; a redirection such as `2>&1` and
its target are dropped), and each simple command's program is found through
the wrappers that run another command: `env`, `timeout`, `uv run`,
`python -m`, `bash -c`, `eval`, `xargs`, `find -exec` and the like. Quoted data
(`git commit -m "..."`) is not a program, and passes.
"""

import io
import json
import re
import shlex
import sys
import tomllib
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator, Mapping
from datetime import UTC, datetime
from http import HTTPStatus
from pathlib import Path

NEW_PACKAGE_DAYS = 30

PIP = "Do not install with pip: it bypasses uv.lock. Add a dependency with `uv add <pkg>` and build the environment with `uv sync`."
GIT_ADD = "Do not stage with `git add -A`, `--all`, `.` or `*`: a blanket add sweeps in scratch files and secrets. Name each path: git add path/one path/two"
NO_VERIFY = "Do not skip the pre-commit hooks (--no-verify, -n, SKIP=, core.hooksPath, uninstall). Fix what they report, then commit normally."
DISCARD = "Do not throw away uncommitted work (git reset --hard, git clean -f, git checkout or restore of the whole tree): git cannot bring it back. `git reset --keep <commit>` stops before it loses a change, `git stash -u` sets changes aside, and naming one path discards only that. If all of it must go, ask the user to run it."
FORCE = "Do not force-push: it deletes commits someone else may have pushed. If the user agreed to rewrite the branch, use --force-with-lease."
ENV_FILE = "Do not print a .env file: its secrets would land in this conversation. `cut -d= -f1 .env` lists the names it sets."
MISSING = "{name}: PyPI has no package named {name}. Check the name with the user before adding anything; an agent's guessed name is what attackers register."
TOO_NEW = "{name} was first published {days} days ago. A package that new is a slopsquatting risk; ask the user to confirm it and add it themselves."

# The line that opens a heredoc, its tag, and its body.
HEREDOC = re.compile(
    r"""^(?P<line>[^\n]*?)<<-?\s*['"]?(?P<tag>\w+)['"]?(?P<rest>[^\n]*)\n(?P<body>.*?)^\s*(?P=tag)\b""",
    re.DOTALL | re.MULTILINE,
)
OPERATOR_CHARS = ";&|()\n`"
# What $(...) runs, up to one level of parentheses inside it.
SUBSTITUTION = re.compile(r"(?<!\\)\$\(((?:[^()]|\([^()]*\))*)\)")
# Words that open a block in the shell: the command comes after them.
KEYWORDS = {"if", "then", "elif", "else", "do", "while", "until", "{", "!"}
# A token of only these, with a < or >, is a redirection such as 2>&1, > f or &> f.
REDIRECT_CHARS = "<>&"
PLAIN_WRAPPERS = {
    "nohup",
    "time",
    "exec",
    "command",
    "nice",
    "sudo",
    "caffeinate",
}
SHELLS = {"bash", "sh", "zsh", "dash"}
PYTHON = re.compile(r"python[\d.]*")
# What uvx runs as an interpreter, 3.13t being the free-threaded build.
INTERPRETER = re.compile(r"(c?python|pypy)[\d.]*t?")
# uv and uvx options that take a separate value; every other option takes none.
UV_VALUE_FLAGS = {
    "--env-file", "--with", "--with-editable", "--with-requirements", "--project",
    "--directory", "--python", "-p", "--package", "--extra", "--group", "--only-group",
    "--no-group", "--index", "--default-index", "--index-url", "--extra-index-url",
    "--find-links", "-f", "--config-file", "--cache-dir", "--config-setting", "-C",
    "--from", "--color", "--allow-insecure-host", "--resolution", "--prerelease",
    "--link-mode", "--exclude-newer", "--python-platform", "--refresh-package",
    "--reinstall-package", "--upgrade-package", "-P", "--keyring-provider",
    "--index-strategy",
}  # fmt: skip
UV_ADD_VALUE_FLAGS = UV_VALUE_FLAGS | {
    "--optional", "-r", "--requirements", "-c", "--constraints", "-m", "--marker",
    "--tag", "--branch", "--rev", "--script", "--bounds",
}  # fmt: skip
INDEX_FLAGS = {
    "--index",
    "--default-index",
    "--index-url",
    "--extra-index-url",
    "--find-links",
    "-f",
}
# Pathspecs that name the whole tree: `.`, `./`, `././`, `:/`, `*`.
WHOLE_TREE = re.compile(r"(\./)*(\.|\*)?/?|:/?\*?")
# Programs that print a file, and those of them whose first argument is a pattern.
SEARCHERS = {"grep", "egrep", "fgrep", "rg", "sed", "awk"}
PRINTERS = SEARCHERS | {
    "cat", "bat", "head", "tail", "less", "more", "nl", "tac", "sort", "strings",
    "xxd", "od", "hexdump", "base64",
}  # fmt: skip
# .env, .env.local and .env*, but not the examples that are committed.
SECRETS = re.compile(r"\.env(\*|\.(?!(example|sample|template|dist)$).+)?")
# git's own options that take a separate value.
GIT_VALUE_FLAGS = {
    "-C",
    "-c",
    "--git-dir",
    "--work-tree",
    "--namespace",
    "--config-env",
}
ENV_VALUE_FLAGS = {"-u", "--unset", "-C", "--chdir", "-S", "--split-string"}
TIMEOUT_VALUE_FLAGS = {"-k", "--kill-after", "-s", "--signal"}
# git commit short options that take a value; letters after one are its value.
COMMIT_VALUE_LETTERS = re.compile(r"[mFCct]")
PATCHED = re.compile(
    r"^\*\*\* (?:(?:Add|Update) File|Move to): (.+?)\s*$", re.MULTILINE
)
REQUIREMENT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")

# Returns the package's first upload time, None when PyPI has no such package,
# or raises OSError when PyPI cannot be asked.
Lookup = Callable[[str], datetime | None]


def pypi_first_upload(name: str) -> datetime | None:
    url = f"https://pypi.org/pypi/{name}/json"
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == HTTPStatus.NOT_FOUND:
            return None
        raise
    uploads = [
        f["upload_time_iso_8601"] for files in data["releases"].values() for f in files
    ]
    if not uploads:
        return None
    return min(datetime.fromisoformat(u) for u in uploads)


class _Source:
    """Shell text for shlex, which skips a comment by reading its whole line.

    The newline stays unread: it ends the command in front of the comment.
    """

    def __init__(self, text: str) -> None:
        self.text = io.StringIO(text)
        self.read = self.text.read
        self.close = self.text.close

    def readline(self) -> str:
        line = self.text.readline()
        if line.endswith("\n"):
            self.text.seek(self.text.tell() - 1)
        return line


def simple_commands(command: str) -> Iterator[list[str]]:
    """Each simple command in `command` as its words, quotes removed."""
    lexer = shlex.shlex(
        # A backslash at a line's end carries the command on to the next line.
        _Source(HEREDOC.sub(r"\g<line>\g<rest>", command).replace("\\\n", " ")),
        posix=True,
        punctuation_chars=OPERATOR_CHARS + "<>",
    )
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError:  # unbalanced quotes: fall back to plain words
        tokens = command.split()
    words: list[str] = []
    target = False
    for token in tokens:
        if target:  # the file or descriptor a redirection names: not a word
            target = False
            continue
        if set(token) & set("<>") and set(token) <= set(REDIRECT_CHARS):
            if words and words[-1].isdigit():  # the 2 of 2>&1
                words.pop()
            target = True
        elif token and set(token) <= set(OPERATOR_CHARS + "<>"):
            if words:
                yield words
            words = []
        else:
            words.append(token)
    if words:
        yield words


def after_options(
    words: list[str], value_flags: set[str] | frozenset[str] = frozenset()
) -> list[str]:
    """`words` past its leading options and NAME=value assignments."""
    i = 0
    while i < len(words) and (
        words[i].startswith("-") or re.fullmatch(r"\w+=.*", words[i])
    ):
        i += 2 if words[i] in value_flags else 1
    return words[i:]


def uv_options(args: list[str]) -> list[str]:
    """uv's own options: what comes before the command it runs."""
    return args[: len(args) - len(after_options(args, UV_VALUE_FLAGS))]


def names_source(options: list[str]) -> bool:
    """Whether --from names the package, so the tool's own name is not one."""
    return any(a.split("=")[0] == "--from" for a in options)


class Guard:
    def __init__(
        self, lookup: Lookup, now: datetime, *, private_index: bool = False
    ) -> None:
        self.lookup = lookup
        self.now = now
        # The project names its own index: PyPI cannot vouch for a name either way.
        self.private_index = private_index
        self.handlers: dict[str, Callable[[list[str]], str | None]] = {
            **dict.fromkeys(PLAIN_WRAPPERS, self.reason_for),
            **dict.fromkeys(SHELLS, self.shell_reason),
            "env": lambda args: self.reason_for(
                env_command(args),
            ),
            "timeout": lambda args: self.reason_for(
                after_options(args, TIMEOUT_VALUE_FLAGS)[1:]
            ),
            "uvx": self.uvx_reason,
            "pre-commit": lambda args: NO_VERIFY if args[:1] == ["uninstall"] else None,
            "uv": self.uv_reason,
            "git": git_reason,
            "eval": lambda args: self.check(" ".join(args)),
            "export": skip_reason,
            "xargs": lambda args: _guard_xargs_find(self, "xargs", args),
            "find": lambda args: _guard_xargs_find(self, "find", args),
        }

    def check(self, command: str) -> str | None:
        """Why `command` is refused, or None."""
        for found in HEREDOC.finditer(command):
            # `bash <<EOF` runs the body; `cat <<EOF` only prints it.
            if any(feeds_shell(w) for w in simple_commands(found["line"])):
                reason = self.check(found["body"])
                if reason:
                    return reason
        before: list[str] = []
        for words in simple_commands(command):
            reason = self.reason_for(words)
            if not reason and before[:1] in (["echo"], ["printf"]):
                # `echo 'pip install x' | sh` runs what it prints.
                reason = (
                    self.check(" ".join(before[1:])) if feeds_shell(words) else None
                )
            if reason:
                return reason
            before = words
        # shlex keeps "$(...)" inside quotes as one word, and the shell runs it.
        for run in SUBSTITUTION.findall(HEREDOC.sub(r"\g<line>\g<rest>", command)):
            reason = self.check(run)
            if reason:
                return reason
        return None

    def reason_for(self, words: list[str]) -> str | None:
        while words and words[0] in KEYWORDS:
            words = words[1:]
        if skip_reason(words):
            return NO_VERIFY
        words = after_options(words)
        if not words:
            return None
        program, args = Path(words[0]).name, words[1:]
        if re.fullmatch(r"pip3?(\.\d+)?", program):
            return PIP if "install" in args else None
        if PYTHON.fullmatch(program):
            return self.run_args(args, set())
        if prints_secrets(program, args):
            return ENV_FILE
        handler = self.handlers.get(program)
        return handler(args) if handler else None

    def shell_reason(self, args: list[str]) -> str | None:
        """`bash -c 'cmd'` and the like run `cmd`."""
        for i, arg in enumerate(args[:-1]):
            if re.fullmatch(r"-[a-z]*c", arg):
                return self.check(args[i + 1])
        return None

    def run_args(self, args: list[str], value_flags: set[str]) -> str | None:
        """Why `uv run`, `uvx` or `python` with `args` is refused, or None."""
        i = 0
        while i < len(args) and args[i].startswith("-"):
            arg = args[i]
            module, rest = None, args[i + 1 :]
            if arg in ("-m", "--module"):
                module, rest = (rest[0] if rest else ""), rest[1:]
            elif arg.startswith("-m") and not arg.startswith("--"):
                module = arg[2:]
            if module is not None:
                return self.reason_for([module, *rest])
            if arg == "-c":
                return None
            i += 2 if arg in value_flags else 1
        return self.reason_for(args[i:])

    def uv_reason(self, args: list[str]) -> str | None:
        rest = after_options(args, UV_VALUE_FLAGS)
        if rest[:2] == ["pip", "install"]:
            return PIP
        if rest[:2] == ["tool", "run"]:
            return self.uvx_reason(rest[2:])
        if rest[:2] == ["tool", "install"]:
            given = rest[2:]
            reason = self.with_reason(given)
            return reason if names_source(given) else reason or self.add_reason(given)
        if rest[:1] == ["run"]:
            return self.with_reason(uv_options(rest[1:])) or self.run_args(
                rest[1:], UV_VALUE_FLAGS
            )
        if rest[:1] == ["add"]:
            return self.add_reason(rest[1:])
        return None

    def with_reason(self, options: list[str]) -> str | None:
        """Why a package uv's `options` name with --with or --from is refused, or None."""
        names: list[str] = []
        for arg, following in zip(options, [*options, ""][1:], strict=True):
            flag, _, value = arg.partition("=")
            if flag in ("--with", "--from"):
                names += (value or following).split(",")
        index = [a for a in options if a.split("=")[0] in INDEX_FLAGS]
        return self.add_reason([*index, *names])

    def uvx_reason(self, args: list[str]) -> str | None:
        """`uvx tool` installs and runs the package named tool, or --from's."""
        options = uv_options(args)
        tool = args[len(options) :]
        reason = self.with_reason(options) or self.run_args(args, UV_VALUE_FLAGS)
        if reason or not tool or names_source(options):
            return reason
        if INTERPRETER.fullmatch(
            tool[0].split("@")[0]
        ):  # the interpreter, not a package
            return self.run_args(tool[1:], set())
        return self.add_reason([*options, tool[0]])

    def add_reason(self, args: list[str]) -> str | None:
        """Why `uv add args` is refused: a requirement PyPI lacks or got recently."""
        if self.private_index or any(a.split("=")[0] in INDEX_FLAGS for a in args):
            return None  # another index: PyPI cannot vouch for it either way
        names = []
        i = 0
        while i < len(args):
            arg = args[i]
            if arg.startswith("-"):
                i += 2 if arg in UV_ADD_VALUE_FLAGS else 1
                continue
            i += 1
            if "/" in arg or ":" in arg or arg.startswith("."):
                continue  # a path, URL or git source, not a PyPI name
            match = REQUIREMENT_NAME.match(arg)
            if match:
                names.append(re.sub(r"[-_.]+", "-", match.group()).lower())
        for name in names:
            try:
                first = self.lookup(name)
            except (OSError, ValueError, KeyError):
                continue  # PyPI unreachable: uv add will fail or succeed on its own
            if first is None:
                return MISSING.format(name=name)
            days = (self.now - first).days
            if days < NEW_PACKAGE_DAYS:
                return TOO_NEW.format(name=name, days=days)
        return None


XARGS_VALUE_FLAGS = {
    "-I", "-i", "--replace", "-n", "--max-args", "-L", "--max-lines",
    "-P", "--max-procs", "-s", "--max-chars", "-E", "-e", "--eof",
    "-d", "--delimiter", "-a", "--arg-file",
}  # fmt: skip


def _guard_xargs_find(guard: "Guard", program: str, args: list[str]) -> str | None:
    """The command xargs or find runs, checked like any other simple command."""
    if program == "xargs":
        return guard.reason_for(after_options(args, XARGS_VALUE_FLAGS))
    for i, arg in enumerate(args):
        if arg in ("-exec", "-execdir", "-ok", "-okdir"):
            run = args[i + 1 :]
            end = next((j for j, a in enumerate(run) if a in (";", "+")), len(run))
            reason = guard.reason_for(run[:end])
            if reason:
                return reason
    return None


def env_command(args: list[str]) -> list[str]:
    """What `env` runs: its options dropped, its NAME=value words kept."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in ENV_VALUE_FLAGS else 1
    return args[i:]


def feeds_shell(words: list[str]) -> bool:
    """Whether this command is a shell that reads its commands from stdin."""
    words = after_options(words)
    return (
        bool(words) and Path(words[0]).name in SHELLS and not after_options(words[1:])
    )


def skip_reason(words: list[str]) -> str | None:
    """`SKIP=hook` in a command's leading assignments, or in `export`, skips that pre-commit hook."""
    for word in words:
        if word.startswith("SKIP=") or word.lower().endswith("=core.hookspath"):
            return NO_VERIFY
        if not re.fullmatch(r"\w+=.*|-\w*", word):
            return None
    return None


def long_option(arg: str, option: str) -> bool:
    """Whether git reads arg as option: it accepts any unambiguous prefix."""
    return len(arg) > len("--no-") and option.startswith(arg)


def git_reason(args: list[str]) -> str | None:
    i = 0
    while i < len(args) and args[i].startswith("-"):
        step = 2 if args[i] in GIT_VALUE_FLAGS else 1
        # -c name=value, -cname=value and --config-env=name=VAR
        setting = "".join(args[i : i + step]).lower()
        if re.match(r"(-c|--config-env=?)core\.hookspath", setting):
            return NO_VERIFY
        i += step
    sub, rest = args[i : i + 1], args[i + 1 :]
    if sub in (["add"], ["stage"]) and any(blanket(a) for a in rest):
        return GIT_ADD
    if sub and discards(sub[0], rest):
        return DISCARD
    if sub == ["push"] and (short_flag(rest, "f") or "--force" in rest):
        return FORCE
    skips = (
        (
            sub in (["commit"], ["push"], ["merge"])
            and any(long_option(a, "--no-verify") for a in rest)
        )
        # -n is --no-verify for commit only (for push it is --dry-run); in -mfoo, foo is the message.
        or (
            sub == ["commit"]
            and any(
                re.fullmatch(r"-[a-zA-Z]+", a)
                and "n" in COMMIT_VALUE_LETTERS.split(a[1:])[0]
                for a in rest
            )
        )
        or (sub == ["config"] and any(a.lower() == "core.hookspath" for a in rest))
    )
    return NO_VERIFY if skips else None


def discards(sub: str, rest: list[str]) -> bool:
    """Whether `git sub rest` throws away uncommitted work across the tree."""
    named = [a for a in rest if not a.startswith("-")]
    whole = any(WHOLE_TREE.fullmatch(a) for a in named if a)
    if sub == "reset":
        return any(long_option(a, "--hard") for a in rest)
    if sub == "clean":
        dry = short_flag(rest, "n") or "--dry-run" in rest
        force = short_flag(rest, "f") or "--force" in rest
        return force and not dry and (whole or not named)
    if sub == "restore":
        staged = short_flag(rest, "S") or "--staged" in rest
        return whole and (not staged or short_flag(rest, "W") or "--worktree" in rest)
    return sub == "checkout" and (whole or short_flag(rest, "f") or "--force" in rest)


def short_flag(args: list[str], letter: str) -> bool:
    """Whether args give a one-letter option, alone or in a cluster such as -fdx."""
    return any(re.fullmatch(rf"-[a-zA-Z]*{letter}[a-zA-Z]*", a) for a in args)


def prints_secrets(program: str, args: list[str]) -> bool:
    """Whether the command would print what a .env file holds."""
    if program not in PRINTERS:
        return False
    if program in SEARCHERS:
        if program not in ("sed", "awk") and any(short_flag(args, x) for x in "qcl"):
            return False  # it answers yes, no or how many
        args = after_options(args)[1:]
    return any(SECRETS.fullmatch(Path(a).name) for a in args)


def blanket(arg: str) -> bool:
    """Whether this argument of `git add` stages the whole tree."""
    return bool(
        arg in ("--all", "--no-ignore-removal")
        or re.fullmatch(r"-[a-zA-Z]*A[a-zA-Z]*", arg)
        or (arg and WHOLE_TREE.fullmatch(arg))
    )


def has_private_index(cwd: str) -> bool:
    """Whether the project cwd is in names an index of its own under [tool.uv]."""
    for folder in (Path(cwd), *Path(cwd).parents):
        try:
            uv = tomllib.loads((folder / "pyproject.toml").read_text())["tool"]["uv"]
        except (OSError, ValueError, KeyError):
            continue
        return any(k in uv for k in ("index", "index-url", "extra-index-url"))
    return False


def tool_call(
    hook: Mapping[str, object],
) -> tuple[str, str, str, dict[str, object], str]:
    """(harness, cwd, tool, its input, its shell command) from any harness's hook JSON.

    Claude Code and Codex send tool_name and tool_input, and only Codex sends
    turn_id. Antigravity sends conversationId, and toolCall for a tool. The
    OpenCode and Pi adapters (adapter.mjs) send Claude Code's shape.
    """
    if "conversationId" in hook or "toolCall" in hook:
        call = hook.get("toolCall")
        call = call if isinstance(call, dict) else {}
        harness, tool, given = "antigravity", call.get("name"), call.get("args")
    else:
        harness = "codex" if "turn_id" in hook else "claude"
        tool, given = hook.get("tool_name"), hook.get("tool_input")
    tool_input: dict[str, object] = given if isinstance(given, dict) else {}
    command = next(
        (tool_input[k] for k in ("command", "cmd", "CommandLine") if tool_input.get(k)),
        "",
    )
    if isinstance(command, list):  # an argv, as older Codex versions send
        command = shlex.join(str(word) for word in command)
    cwd = str(tool_input.get("Cwd") or hook.get("cwd") or Path.cwd())
    return harness, cwd, str(tool or ""), tool_input, str(command)


def self_test() -> None:
    now = datetime(2026, 1, 31, tzinfo=UTC)
    known = {
        "requests": datetime(2011, 2, 14, tzinfo=UTC),
        "fresh-pkg": datetime(2026, 1, 21, tzinfo=UTC),
    }

    def lookup(name: str) -> datetime | None:
        if name == "offline":
            raise OSError
        return known.get(name)

    check = Guard(lookup, now).check
    refused = {
        "pip install requests": PIP,
        "python3 -m pip install x": PIP,
        "uv pip install x": PIP,
        "uv run python -m pip install x": PIP,
        "bash -c 'pip install x'": PIP,
        "git add -A": GIT_ADD,
        "git add .": GIT_ADD,
        "cd x && git add --all": GIT_ADD,
        "git commit --no-verify -m x": NO_VERIFY,
        "git commit -nm x": NO_VERIFY,
        "git -c core.hooksPath=/dev/null commit -m x": NO_VERIFY,
        "git add -vA": GIT_ADD,
        "git add ./": GIT_ADD,
        "git add :/": GIT_ADD,
        "git add '*'": GIT_ADD,
        "git commit -anm x": NO_VERIFY,
        "git push --no-verify": NO_VERIFY,
        "SKIP=gitleaks git commit -m x": NO_VERIFY,
        "env SKIP=mypy git push": NO_VERIFY,
        "export SKIP=pytest; git push": NO_VERIFY,
        "git config core.hooksPath /dev/null": NO_VERIFY,
        "eval 'pip install x'": PIP,
        "xargs pip install evil": PIP,
        "echo x | xargs -n1 pip install evil": PIP,
        "xargs -I{} git add -A": GIT_ADD,
        "find . -name '*.txt' -exec pip install evil ;": PIP,
        "find . -execdir git add --all +": GIT_ADD,
        "uv add no-such-pkg": MISSING.format(name="no-such-pkg"),
        "uv add --dev 'Fresh_Pkg>=1.0'": TOO_NEW.format(name="fresh-pkg", days=10),
        "uv add no-such-pkg 2>&1 | tail -1": MISSING.format(name="no-such-pkg"),
        "git add -A 2>/dev/null": GIT_ADD,
        "diff <(pip install x) y": PIP,
        "python3 -mpip install x": PIP,
        "echo `pip install x`": PIP,
        "bash <<EOF\npip install x\nEOF": PIP,
        "echo 'pip install x' | sh": PIP,
        "timeout -k 5 10 pip install x": PIP,
        "if true; then pip install x; fi": PIP,
        "for i in 1; do git add -A; done": GIT_ADD,
        "{ git add -A; }": GIT_ADD,
        "git stage -A": GIT_ADD,
        "git add ././": GIT_ADD,
        "git add --no-ignore-removal": GIT_ADD,
        "git commit --no-veri -m x": NO_VERIFY,
        "git --git-dir .git commit --no-verify -m x": NO_VERIFY,
        "git -ccore.hooksPath=/dev/null commit -m x": NO_VERIFY,
        "GIT_CONFIG_KEY_0=core.hooksPath git commit -m x": NO_VERIFY,
        "env -u X SKIP=check git push": NO_VERIFY,
        "pre-commit uninstall": NO_VERIFY,
        "git reset --hard": DISCARD,
        "git reset -q --hard HEAD~1": DISCARD,
        "git clean -fdx": DISCARD,
        "git clean -d --force .": DISCARD,
        "git checkout -- .": DISCARD,
        "git checkout -f main": DISCARD,
        "git restore .": DISCARD,
        "git restore --staged --worktree .": DISCARD,
        "git fetch && git push -f origin x": FORCE,
        "git push --force": FORCE,
        "cat .env": ENV_FILE,
        "head -5 sub/.env.local | sort": ENV_FILE,
        "grep KEY .env": ENV_FILE,
        "cat .env*": ENV_FILE,
        'echo "$(cat .env)"': ENV_FILE,
        "uv run pre-commit uninstall": NO_VERIFY,
        "uvx no-such-pkg": MISSING.format(name="no-such-pkg"),
        "uvx --from no-such-pkg tool": MISSING.format(name="no-such-pkg"),
        "uv tool install no-such-pkg": MISSING.format(name="no-such-pkg"),
        "uvx python@3.12 -m pip install x": PIP,
        "uv tool install tool --from no-such-pkg": MISSING.format(name="no-such-pkg"),
        "ls # note\npip install x": PIP,
        "git add \\\n  -A": GIT_ADD,
        'X="$(pip install x)"': PIP,
        'echo "$(cd a && (git add -A))"': GIT_ADD,
        "uv run --with no-such-pkg x": MISSING.format(name="no-such-pkg"),
        "uv run --with=requests,no-such-pkg x": MISSING.format(name="no-such-pkg"),
    }
    for command, reason in refused.items():
        assert check(command) == reason, command
    allowed = [
        "pip list",
        "uv pip list",
        "git add src/a.py",
        'git commit -m "never pip install or git add ."',
        "git commit -m x",
        "git commit -mnew",
        "git push -n origin main",
        "git add -u src",
        "echo SKIP=x",
        "uv add requests",
        "uv add 'requests[socks]>=2' --group dev",
        "uv add offline",
        "uv add ./local-pkg git+https://github.com/a/b",
        "uv add --index https://example.com/simple private-pkg",
        "uv add requests 2>&1 | tail -1",
        "uv add requests > log.txt",
        "uv add requests &>/dev/null",
        "uv add 'requests>=2' 2> err.txt",
        "uv run pytest",
        "cat <<EOF\npip install x\nEOF",
        "find . -name '*.py' -exec ruff check {} +",
        "git ls-files | xargs wc -l",
        "git add .github/workflows/ci.yml ./src .gitignore",
        "git commit --no-edit -m x",
        "git log --no-merges",
        "uvx requests",
        "git reset HEAD src/a.py",
        "git reset --keep HEAD~1",
        "git clean -nfd",
        "git clean -fd build",
        "git checkout main",
        "git checkout -b feat",
        "git checkout -- src/a.py",
        "git restore --staged .",
        "git push --force-with-lease",
        "git push --follow-tags",
        "cat .env.example",
        "cp .env.example .env",
        "grep -rn .env src",
        "grep -q '^KEY=' .env",
        "cut -d= -f1 .env",
        "ls -la .env",
        "uvx python3.12 --version",
        "uvx python@3.12",
        "uvx python3.13t",
        "uvx pypy@3.10",
        "git add \\\n  src/a.py",
        "uvx --index https://example.com/simple private-pkg",
        "uv run --index https://example.com/simple --with private-pkg x",
        "uv tool install --from git+https://x/y no-such-pkg",
        "uv tool install no-such-pkg --from git+https://x/y",
        "git add src/a.py  # stage it\nls .",
        "uv add requests  # http client\npytest tests",
        "git commit -m \"$(cat <<'EOF'\nnever pip install\nEOF\n)\"",
        "uv run --with requests python x.py --with no-such-pkg",
        "uv run --project sub pytest",
        "uv run pre-commit install",
        "env -u X uv sync",
        "bash scripts/x.sh <<EOF\npip install x\nEOF",
        "echo 'pip install x' | grep pip",
        "if true; then uv sync; fi",
    ]
    for command in allowed:
        assert check(command) is None, command
    private = Guard(lookup, now, private_index=True).check
    assert private("uv add no-such-pkg") is None, "the project has its own index"
    argv = {"turn_id": "1", "tool_input": {"command": ["git", "add", "-A"]}}
    assert tool_call(argv)[::4] == ("codex", "git add -A"), "Codex"
    call = {"name": "run_command", "args": {"CommandLine": "ls", "Cwd": "/x"}}
    assert tool_call({"toolCall": call})[:3] == ("antigravity", "/x", "run_command")
    patch = "*** Begin Patch\n*** Update File: a.py\n@@\n*** Add File: b c.py\n+x\n"
    assert edited_files({"command": patch}) == ["a.py", "b c.py"], "Codex's patch"
    assert edited_files({"Path": "/x/a.py"}) == ["/x/a.py"], "Antigravity"
    print("self-test passed")


def edited_files(tool_input: Mapping[str, object]) -> list[str]:
    """The files an edit tool's input names, in any harness's spelling."""
    named = [tool_input.get(k) for k in ("file_path", "notebook_path", "Path")]
    # Codex's apply_patch sends the whole patch as its command.
    named += PATCHED.findall(str(tool_input.get("command") or ""))
    return [str(path) for path in named if path]


def main() -> int:
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        return 0
    try:
        harness, cwd, _, _, command = tool_call(json.load(sys.stdin))
    except (ValueError, AttributeError):
        return 0
    guard = Guard(
        pypi_first_upload, datetime.now(UTC), private_index=has_private_index(cwd)
    )
    reason = guard.check(command)
    if harness == "antigravity":  # a non-zero exit would let the command run
        print(json.dumps({"decision": "deny", "reason": reason} if reason else {}))
        return 0
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
