"""The check that pages and anchors linked from outside the docs still exist."""

from pathlib import Path

import pytest
from docs_tools.inbound import LINKS_FILE, main, missing, read_links


@pytest.fixture
def site(tmp_path: Path) -> Path:
    page = tmp_path / "guides" / "run" / "index.html"
    page.parent.mkdir(parents=True)
    page.write_text(
        '<h2 id="present">Present</h2>\n'
        '<div data-md-id="other-attribute"></div>\n'
        '<!-- <a id="commented-out"></a> -->\n'
        '<code>id="shown-as-text"</code>\n',
        encoding="utf-8",
    )
    return tmp_path


def test_present_page_and_anchor(site):
    assert missing(site, ["guides/run/", "guides/run/#present"]) == []


@pytest.mark.parametrize(
    "link",
    [
        "guides/run/#absent",
        "guides/gone/",
        "guides/gone/#present",
        "guides/run/#other-attribute",
        "guides/run/#commented-out",
        "guides/run/#shown-as-text",
    ],
)
def test_missing_link_is_returned(site, link):
    assert missing(site, ["guides/run/", link]) == [link]


def test_read_links_skips_comments_and_blank_lines(tmp_path):
    path = tmp_path / "links.txt"
    path.write_text("# a comment\n\n  pricing/  \nfile-schemas/#external-apps\n", encoding="utf-8")
    assert read_links(path) == ["pricing/", "file-schemas/#external-apps"]


def test_committed_list_has_the_linked_anchors():
    links = read_links(LINKS_FILE)
    assert "file-schemas/#schema-offering_v1" in links
    assert "guides/container-services/#persistent-storage" in links
    assert len(links) == len(set(links))


def test_cli_prints_each_missing_link_and_exits_1(tmp_path, capsys):
    assert main([str(tmp_path)]) == 1
    out = capsys.readouterr().out
    for link in read_links(LINKS_FILE):
        assert f"missing: {link}\n" in out


def test_cli_exits_0_when_nothing_is_missing(tmp_path):
    for link in read_links(LINKS_FILE):
        path, _, anchor = link.partition("#")
        page = tmp_path / path / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        with page.open("a", encoding="utf-8") as handle:
            handle.write(f'<h2 id="{anchor}">x</h2>\n')
    assert main([str(tmp_path)]) == 0


@pytest.mark.parametrize("argv", [[], ["a", "b"]])
def test_cli_usage(argv):
    assert main(argv) == 2
