"""Find ``usvc seller`` commands written in the docs that the CLI does not have.

A command is read from ``usvc seller`` (or ``usvc_seller``) up to a backtick, a
newline not escaped with ``\\``, ``#``, ``;``, ``&``, ``</``, an em dash, or a
``|`` outside ``[...]``. The shorthands ``{a,b}-x`` and ``a/b`` stand for each
command they name. Put ``<!-- command-check: ignore -->`` on the line above a command
that is meant not to exist.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from typer.main import get_command

IGNORE = "<!-- command-check: ignore -->"

# ``_`` may come before the name (_emphasis_).
_START = re.compile(r"(?<![^\W_]|-)(?:usvc[ \t]+seller|usvc_seller)(?![^\W_]|-)")
# Markup or a possessive closing right on the name: no command follows.
_NAME_ONLY = re.compile(r"""(?:[*_"']+(?!\w)|'s\b)""")
# One piece of a command line; whatever matches no branch ends the command.
_PIECE = re.compile(
    r"""
    (?P<space> \\\r?\n | [ \t]+ )
  | (?P<quoted> (?<![^\s=\[]) (?: '[^'`\n]*' | "[^"`\n]*" ) )
  | (?P<open> \[ )
  | (?P<close> \] )
  | (?P<pipe> \\?\| )
  | (?P<word> (?: [^\s\[\]|`#;&\\<\u2014] | <(?!/) | \\(?![\r\n|]) )+ )
    """,
    re.VERBOSE,
)
_OPTION = re.compile(r"--?[A-Za-z]")
_BRACES = re.compile(r"([^{}]*)\{([^{}]*,[^{}]*)\}([^{}]*)")


@dataclass(frozen=True)
class Finding:
    path: Path
    line: int
    kind: Literal["command", "option"]
    token: str
    text: str


def _read_command(text: str, pos: int) -> tuple[list[str], int]:
    """Return the words of the command continuing at ``pos``, and where it ends."""
    words: list[str] = []
    depth = 0
    while match := _PIECE.match(text, pos):
        kind = match.lastgroup
        if kind == "pipe" and not depth:
            break
        if kind == "open":
            depth += 1
        elif kind == "close":
            depth -= 1
        elif kind in ("word", "quoted"):
            words.append(match.group())
        pos = match.end()
    return words, pos


def _strip(word: str) -> str:
    """Drop the punctuation and markup touching ``word``."""
    return word.lstrip("(*_\"'").rstrip("),.:?!\u2026*_\"'")


def _is_placeholder(word: str) -> bool:
    """Whether ``word``, in a command position, stands for something else (NAME, <command>, $CMD)."""
    return word.startswith(("<", "{", "$")) or "..." in word or not any(c.islower() for c in word)


def _unknown_tokens(words: list[str], node: Any) -> list[tuple[Literal["command", "option"], str]]:
    """Walk ``words`` down the command tree and return those it does not have."""
    unknown: list[tuple[Literal["command", "option"], str]] = []
    takes_value = False
    for index, raw in enumerate(words):
        if takes_value:
            takes_value = False
            continue
        if raw == "--":
            break
        quoted = len(raw) > 1 and raw[0] in "\"'" and raw[-1] == raw[0]
        word = _strip(raw)
        subcommands = getattr(node, "commands", None)
        if _OPTION.match(word):
            if quoted:
                continue
            flags, equals, _ = word.partition("=")
            for name in map(_strip, flags.split("/")):
                option = next((p for p in node.params if name in (*p.opts, *p.secondary_opts)), None)
                if option is None:
                    if name != "--help" and _OPTION.match(name):
                        unknown.append(("option", name))
                else:
                    takes_value = not (equals or getattr(option, "is_flag", False) or getattr(option, "count", False))
        elif subcommands is not None and word:
            if braces := _BRACES.fullmatch(word):
                before, inside, after = braces.groups()
                names = [before + choice + after if "..." not in choice else choice for choice in inside.split(",")]
            elif _is_placeholder(word):
                # Which command follows is unknown, so its options cannot be checked.
                break
            else:
                names = word.split("/")
            # Each name the word stands for is followed by the same remaining words.
            for name in filter(None, map(_strip, names)):
                if name in subcommands:
                    unknown += _unknown_tokens(words[index + 1 :], subcommands[name])
                elif not _is_placeholder(name):
                    unknown.append(("command", name))
            break
    return list(dict.fromkeys(unknown))


def check_text(text: str, path: Path, root: Any) -> list[Finding]:
    """Check every command in ``text`` against ``root``, a click-style command."""
    lines = text.split("\n")
    findings: list[Finding] = []
    for start in _START.finditer(text):
        line = text.count("\n", 0, start.start()) + 1
        if (line > 1 and lines[line - 2].strip() == IGNORE) or _NAME_ONLY.match(text, start.end()):
            continue
        words, end = _read_command(text, start.end())
        command = text[start.start() : end].strip()
        findings += [Finding(path, line, kind, token, command) for kind, token in _unknown_tokens(words, root)]
    return findings


def check_repo(repo: Path) -> list[Finding]:
    """Check the README, docs and skills of the repository at ``repo``."""
    from unitysvc_sellers.cli import app

    root = get_command(app)
    pages = [repo / "README.md", *sorted(repo.glob("docs/**/*.md")), *sorted(repo.glob("skills/**/*.md"))]
    findings: list[Finding] = []
    for page in pages:
        relative = page.relative_to(repo).as_posix()
        if relative == "docs/cli-reference.md" or relative.startswith(("docs/superpowers/", "docs/dev-notes/")):
            continue
        if page.is_file():
            findings += check_text(page.read_text(encoding="utf-8"), page, root)
    return findings
