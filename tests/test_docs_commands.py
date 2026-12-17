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
        # punctuation or markup touching a wrong command does not hide it
        ("**usvc seller services activate**", "activate"),
        ("*usvc seller services activate*", "activate"),
        ("_usvc seller services activate_", "activate"),
        ("<code>usvc seller services activate</code>", "activate"),
        ('echo "run usvc seller services activate"', "activate"),
        ("usvc seller services activate?", "activate"),
        ("usvc seller services activate!", "activate"),
        ("usvc seller services activate\u2026", "activate"),
        ("usvc seller services activate\u2014then", "activate"),
        ("usvc seller services activate/deactivate", "activate"),
        ("usvc seller services activate/deactivate", "deactivate"),
        ("usvc seller services list/activate", "activate"),
        ("usvc seller services Activate", "Activate"),
        ("**usvc seller specs upload --type**", "--type"),
        ("usvc seller specs upload --submit/--dryrun", "--dryrun"),
        # brace shorthand names each command it stands for
        ("`usvc seller services {list,show,run,skip,unskip}-test`", "list-test"),
        ("`usvc seller specs {list,run,show}-test`", "run-test"),
        ("usvc seller secrets {list,show} --value x", "--value"),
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
        "usvc seller services {list-tests,show-test,run-tests,skip-test,unskip-test}",
        "usvc seller specs {list,run}-tests --help",
        "usvc seller services {list,show,submit,...}",
        "usvc seller services list/show --format json",
        "usvc seller $GROUP <command>",
        "usvc seller services NAME",
        '"usvc seller specs validate --help"',
        "**usvc seller specs validate --help**",
        "<code>usvc seller specs validate</code> --not-checked",
        "**usvc seller** is the CLI",
        "<code>usvc seller</code> is the CLI",
        'the "usvc seller" tool',
        "usvc seller's commands",
        "usvc seller specs upload '--not checked'",
        # identifiers are not commands
        "usvc_seller_client = 1",
        "usvc_seller_api_key: str",
        "from usvc_seller.cli import app",
        "see usvc_seller/cli.py",
        "test_usvc_seller is here",
        "self._usvc_seller is None",
        "_usvc_seller is private",
        # prose around the name
        "Read the docs for usvc seller. Then go.",
        "See usvc seller specs. For more, read on.",
        "See usvc seller specs validate. Pass --nothing elsewhere.",
        "(see usvc seller specs) For more",
        "In usvc seller specs, Upload is last.",
        "[usvc seller](cli-reference.md) is the CLI",
        "[usvc seller specs](x.md) lists them",
        # characters touching a correct command
        "usvc seller specs validate<br>",
        "usvc seller specs<br/>Then",
        '{"cmd": "usvc seller specs validate"}',
        "${usvc seller specs validate}",
        "\u201cusvc seller specs validate\u201d",
        "\u2018usvc seller specs upload --submit\u2019",
        "usvc seller specs validate\u2019s output",
        "usvc seller specs validate\u2013then",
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
