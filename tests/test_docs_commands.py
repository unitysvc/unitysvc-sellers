"""Every ``usvc seller`` command written in the docs exists in the CLI."""

from pathlib import Path

import pytest
from docs_tools.commands import Finding, check_repo, check_text
from typer.main import get_command

from unitysvc_sellers.cli import app

REPO = Path(__file__).resolve().parents[1]
ROOT = get_command(app)
P = Path("page.md")


@pytest.mark.parametrize(
    "text,token",
    [
        ("usvc seller services activate --local-ids", "activate"),
        ("usvc seller specs upload --type groups", "--type"),
        ("usvc seller specs upload \\\n  --dryrun", "--dryrun"),
        ("`usvc seller secrets set NAME [--value V | --value-file P]`", "--value-file"),
        ("| x | `usvc seller secrets create NAME` |", "create"),
        ("usvc_seller params instantiate x", "params"),
    ],
)
def test_flags_unknown(text, token):
    assert token in [f.token for f in check_text(text, P, ROOT)]


@pytest.mark.parametrize(
    "text",
    [
        "usvc seller specs upload 'acme/*' --submit",
        "the `usvc seller` CLI",
        "<!-- command-check: ignore -->\nThe old `usvc seller groups refresh` is gone",
        "usvc seller specs ...",
        "usvc seller <group> <command> --anything",
        "usvc seller services {list,show}-test",
        "usvc seller services|templates|promotions",
        "usvc seller --version",
        "usvc seller specs upload --help",
        "usvc seller specs upload --state=state.json  # --not-checked",
        "usvc seller specs upload --report 'a; --not-checked' --submit",
        "usvc seller specs validate && other --not-checked",
        "usvc seller specs validate | grep --not-checked",
        "`usvc seller specs validate` takes no --such flag",
        "import unitysvc_sellers  # my-usvc_seller-tool --x",
    ],
)
def test_accepts(text):
    assert check_text(text, P, ROOT) == []


def test_finding_locates_the_command():
    text = "intro\n\n    $ usvc seller specs upload --type groups  # why\n"
    assert check_text(text, P, ROOT) == [Finding(P, 3, "option", "--type", "usvc seller specs upload --type groups")]


def test_ignore_comment_covers_only_the_next_line():
    text = "<!-- command-check: ignore -->\nusvc seller nope\nusvc seller nope"
    assert [f.line for f in check_text(text, P, ROOT)] == [3]


def test_check_repo_reads_hand_written_docs_only(tmp_path):
    checked = ["README.md", "docs/guides/a.md", "skills/s/SKILL.md"]
    skipped = ["docs/cli-reference.md", "docs/superpowers/plans/p.md", "docs/dev-notes/n.md", "other/x.md"]
    for name in checked + skipped:
        page = tmp_path / name
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text("usvc seller nope\n")
    found = [f.path.relative_to(tmp_path).as_posix() for f in check_repo(tmp_path)]
    assert sorted(found) == sorted(checked)


@pytest.mark.xfail(strict=True, reason="fixed in the next commit")
def test_repo_docs_use_only_real_commands():
    assert check_repo(REPO) == []
