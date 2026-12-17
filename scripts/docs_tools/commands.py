"""Find ``usvc seller`` commands written in the docs that the CLI does not have.

A command is read from ``usvc seller`` (or ``usvc_seller``) up to a backtick, a
newline not escaped with ``\\``, ``#``, ``;``, ``&``, an HTML tag, a dash (en or
em), the end of a sentence, or a ``|`` or ``]`` outside ``[...]``. Only space may
separate it from ``usvc seller``. The shorthands ``{a,b}-x`` and ``a/b`` stand for each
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

# ``_`` may come before the name, as emphasis (see ``_is_identifier``).
_START = re.compile(r"(?<![^\W_]|-)(?:usvc[ \t]+seller|usvc_seller)(?![^\W_]|-)")
# What must follow the name for a command to follow it.
_SEPARATOR = re.compile(r"[ \t]|\\\r?\n")
# One piece of a command line; whatever matches no branch ends the command.
_PIECE = re.compile(
    r"""
    (?P<space> \\\r?\n | [ \t]+ )
  | (?P<quoted> (?<![^\s=\[]) (?: '[^'`\n]*' | "[^"`\n]*" ) )
  | (?P<open> \[ )
  | (?P<close> \] )
  | (?P<pipe> \\?\| )
  | (?P<word> (?: [^\s\[\]|`#;&\\<\u2013\u2014] | <(?!/|(?:br|wbr|sup|sub)\b) | \\(?![\r\n|]) )+ )
    """,
    re.VERBOSE,
)
_OPTION = re.compile(r"--?[A-Za-z]")
_BRACES = re.compile(r"([^{}]*)\{([^{}]*,[^{}]*)\}([^{}]*)")
_QUOTES = "\"'\u201c\u201d\u2018\u2019"
_MARKUP = "*_" + _QUOTES
# A word closing a sentence; in a command position, a clause is enough.
_SENTENCE_END = re.compile(rf"[A-Za-z>][{_MARKUP})\]}}]*(?<!\.)[.?!\u2026][{_MARKUP})]*$")
_CLAUSE_END = re.compile(rf"[.?!,:)\u2026][{_MARKUP}]*$")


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
        if kind in ("pipe", "close") and not depth:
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
    previous = None
    while word != previous:
        previous = word
        word = word.lstrip("(" + _MARKUP).rstrip("),.:?!\u2026" + _MARKUP)
        word = re.sub(r"['\u2019]s$", "", word)
        # A brace closing something opened before the word, not a shorthand's.
        if word.endswith("}") and word.count("}") > word.count("{"):
            word = word[:-1]
    return word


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
            if _SENTENCE_END.search(raw):
                break
            continue
        if raw == "--":
            break
        quoted = len(raw) > 1 and raw[0] in "\"'" and raw[-1] == raw[0]
        word = _strip(raw)
        ends = not quoted and bool(_SENTENCE_END.search(raw))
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
            rest = [] if _CLAUSE_END.search(raw) else words[index + 1 :]
            for name in filter(None, map(_strip, names)):
                if name in subcommands:
                    unknown += _unknown_tokens(rest, subcommands[name])
                elif not _is_placeholder(name):
                    unknown.append(("command", name))
            break
        if ends:
            break
    return list(dict.fromkeys(unknown))


def _is_identifier(text: str, start: re.Match[str]) -> bool:
    """Whether the name is part of an identifier such as ``test_usvc_seller``."""
    underscores = re.search(r"_*$", text[: start.start()]).group()
    if not underscores:
        return False
    before = text[: start.start() - len(underscores)][-1:]
    line = text[start.end() :].split("\n", 1)[0]
    # Emphasis opens outside a word and closes further along the line.
    closed = re.search(rf"(?<=[^\s_]){underscores}(?![\w])", line)
    return before.isalnum() or before == "." or not closed


def check_text(text: str, path: Path, root: Any) -> list[Finding]:
    """Check every command in ``text`` against ``root``, a click-style command."""
    lines = text.split("\n")
    findings: list[Finding] = []
    for start in _START.finditer(text):
        line = text.count("\n", 0, start.start()) + 1
        if line > 1 and lines[line - 2].strip() == IGNORE:
            continue
        if not _SEPARATOR.match(text, start.end()) or _is_identifier(text, start):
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
        if relative == "docs/reference/cli.md" or relative.startswith(("docs/superpowers/", "docs/dev-notes/")):
            continue
        if page.is_file():
            findings += check_text(page.read_text(encoding="utf-8"), page, root)
    return findings
