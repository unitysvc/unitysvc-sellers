"""``usvc seller blogs``: folders are checked offline, uploads are matched by
slug and never publish."""

from __future__ import annotations

import asyncio
import json
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner

from unitysvc_sellers.blog_folders import load_post
from unitysvc_sellers.client import Client
from unitysvc_sellers.commands import blogs

runner = CliRunner()


def _write_post(root: Path, slug: str = "my-post", content: str = "# Hello\n", **over: Any) -> Path:
    folder = root / "blogs" / slug
    folder.mkdir(parents=True)
    post = {"slug": slug, "title": "Use UnitySVC with Something", **over}
    (folder / "post.json").write_text(json.dumps(post), encoding="utf-8")
    (folder / "content.md").write_text(content, encoding="utf-8")
    return folder


class FakeBlogs:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []
        self.calls: list[tuple[str, Any]] = []

    async def list(self, *, slug: str | None = None, **_: Any) -> Any:
        return SimpleNamespace(data=[r for r in self.rows if slug in (None, r["slug"])])

    async def create(self, body: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("create", body))
        row = {"id": "p-1", "slug": body["slug"], "status": "draft"}
        self.rows.append(row)
        return row

    async def update(self, post_id: str, body: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("update", body))
        return self.rows[0]

    async def submit(self, post_id: str) -> dict[str, Any]:
        self.calls.append(("submit", post_id))
        row = self.rows[0]
        row["revision_status" if row["status"] == "published" else "status"] = "pending"
        return row


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeBlogs:
    fake_blogs = FakeBlogs()

    @asynccontextmanager
    async def _client(*_: Any) -> Any:
        yield SimpleNamespace(blogs=fake_blogs, _client=None)

    monkeypatch.setattr(blogs, "async_client", _client)
    return fake_blogs


def test_a_new_post_is_created_as_a_draft(tmp_path: Path, fake: FakeBlogs) -> None:
    _write_post(tmp_path, tags=["a"])

    result = runner.invoke(blogs.app, ["upload", "-d", str(tmp_path)])

    assert result.exit_code == 0, result.output
    [(verb, body)] = fake.calls
    assert verb == "create"
    assert body == {
        "slug": "my-post",
        "title": "Use UnitySVC with Something",
        "content": "# Hello\n",
        "excerpt": None,
        "tags": ["a"],
    }


def test_an_existing_slug_is_updated_and_submitted(tmp_path: Path, fake: FakeBlogs) -> None:
    _write_post(tmp_path)
    fake.rows = [{"id": "p-1", "slug": "my-post", "status": "published", "revision_status": "draft"}]

    result = runner.invoke(blogs.app, ["upload", "-d", str(tmp_path), "--submit"])

    assert result.exit_code == 0, result.output
    assert [verb for verb, _ in fake.calls] == ["update", "submit"]
    assert "slug" not in fake.calls[0][1]
    assert "published, revision pending" in result.output


def test_nothing_to_submit_is_not_submitted(tmp_path: Path, fake: FakeBlogs) -> None:
    _write_post(tmp_path)
    fake.rows = [{"id": "p-1", "slug": "my-post", "status": "published"}]

    result = runner.invoke(blogs.app, ["upload", "-d", str(tmp_path), "--submit"])

    assert result.exit_code == 0, result.output
    assert [verb for verb, _ in fake.calls] == ["update"]


def test_submit_names_the_post_by_slug(fake: FakeBlogs) -> None:
    fake.rows = [{"id": "p-1", "slug": "my-post", "status": "draft"}]

    found = runner.invoke(blogs.app, ["submit", "my-post"])
    missing = runner.invoke(blogs.app, ["submit", "other"])

    assert (found.exit_code, missing.exit_code) == (0, 1)
    assert fake.calls == [("submit", "p-1")]


@pytest.mark.parametrize(
    ("over", "content", "message"),
    [
        ({"status": "published"}, "x", "unknown key(s) in post.json: status"),
        ({"author_name": "Me"}, "x", "unknown key(s) in post.json: author_name"),
        ({"title": "no"}, "x", "title is required"),
        ({}, "![a](missing.png)", "missing file: missing.png"),
        ({"banner": "http://example.com/a.png"}, "x", "banner URL must be https"),
    ],
)
def test_an_invalid_post_is_reported(tmp_path: Path, over: dict[str, Any], content: str, message: str) -> None:
    source = load_post(_write_post(tmp_path, content=content, **over))

    assert any(message in error for error in source.errors), source.errors


def test_code_and_site_links_are_not_missing_files(tmp_path: Path) -> None:
    content = "[m](/market) [a](#x) [u](https://e.com)\n```\n![a](nope.png)\n```\n`[a](nope)`"

    assert load_post(_write_post(tmp_path, content=content)).errors == []


def test_a_platform_topic_link_is_not_a_missing_file(tmp_path: Path) -> None:
    content = "A [wallet](?topic=wallet) pays, see [seller docs][docs].\n\n[docs]: ?topic=seller"

    assert load_post(_write_post(tmp_path, content=content)).errors == []


def test_an_invalid_folder_blocks_every_upload(tmp_path: Path, fake: FakeBlogs) -> None:
    _write_post(tmp_path)
    _write_post(tmp_path, slug="broken", title="no")

    result = runner.invoke(blogs.app, ["upload", "-d", str(tmp_path)])

    assert result.exit_code == 1
    assert fake.calls == []


def test_since_uploads_only_changed_posts(tmp_path: Path, fake: FakeBlogs) -> None:
    def git(*args: str) -> None:
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run(["git", *identity, *args], cwd=tmp_path, check=True, capture_output=True)

    _write_post(tmp_path, slug="old-post")
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "base")
    _write_post(tmp_path, slug="new-post")

    result = runner.invoke(blogs.app, ["upload", "-d", str(tmp_path), "--since", "HEAD"])

    assert result.exit_code == 0, result.output
    assert [body["slug"] for _, body in fake.calls] == ["new-post"]


@pytest.fixture
def uploads(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """Every file sent to storage; the fake names each one after its file."""
    sent: list[Path] = []

    def upload(_client: Any, path: Path) -> str:
        sent.append(path)
        return f"key-{path.name}"

    monkeypatch.setattr(blogs, "_upload_one", upload)
    return sent


def _outside(tmp_path: Path) -> Path:
    secret = tmp_path / "secret.txt"
    secret.write_text("not for storage", encoding="utf-8")
    return secret


def _upload(tmp_path: Path) -> Any:
    return runner.invoke(blogs.app, ["upload", "-d", str(tmp_path)])


@pytest.mark.parametrize("reference", ["../../secret.txt", "%2E%2E/%2E%2E/secret.txt", "../../secret.txt#top"])
def test_a_file_outside_the_post_folder_is_never_uploaded(
    tmp_path: Path, fake: FakeBlogs, uploads: list[Path], reference: str
) -> None:
    _outside(tmp_path)
    folder = _write_post(tmp_path, content=f"![x]({reference})\n![fine](ok.png)")
    (folder / "ok.png").write_bytes(b"png")

    result = _upload(tmp_path)

    assert result.exit_code == 1
    assert "outside the post folder" in result.output
    assert uploads == [] and fake.calls == []


def test_an_absolute_path_is_not_looked_up_or_uploaded(tmp_path: Path, fake: FakeBlogs, uploads: list[Path]) -> None:
    secret = _outside(tmp_path)
    _write_post(tmp_path, content=f"![x]({secret.as_posix()})")

    _upload(tmp_path)

    # A site link on a POSIX path, an absolute path on Windows: either way the file stays where it is.
    assert uploads == []


def test_a_symlink_out_of_the_post_folder_is_never_uploaded(
    tmp_path: Path, fake: FakeBlogs, uploads: list[Path]
) -> None:
    secret = _outside(tmp_path)
    folder = _write_post(tmp_path, content="![x](link.txt)")
    try:
        (folder / "link.txt").symlink_to(secret)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not available here")

    result = _upload(tmp_path)

    assert result.exit_code == 1 and "outside the post folder" in result.output
    assert uploads == [] and fake.calls == []


def test_upload_checks_again_before_sending_anything(tmp_path: Path, fake: FakeBlogs, uploads: list[Path]) -> None:
    """A caller that skips ``validate`` still cannot send a file from outside the folder."""
    _outside(tmp_path)
    folder = _write_post(tmp_path, content="![ok](ok.png) ![x](../../secret.txt)")
    (folder / "ok.png").write_bytes(b"png")
    source = load_post(folder)
    source.errors.clear()

    with pytest.raises(ValueError, match="outside the post folder"):
        asyncio.run(blogs.upload_post(SimpleNamespace(blogs=fake, _client=None), source))  # type: ignore[arg-type]

    assert uploads == [] and fake.calls == []


def test_a_title_on_an_image_is_kept_and_the_path_is_rewritten(
    tmp_path: Path, fake: FakeBlogs, uploads: list[Path]
) -> None:
    folder = _write_post(tmp_path, content='![chart](plot.png "Title") <img src="plot.png" alt="a">')
    (folder / "plot.png").write_bytes(b"png")

    assert _upload(tmp_path).exit_code == 0

    content = fake.calls[0][1]["content"]
    base = "${UNITYSVC_S3_BASE_URL}/key-plot.png"
    assert content == f'![chart]({base} "Title") <img src="{base}" alt="a">'
    assert uploads == [folder / "plot.png"]  # once, though referenced twice


def test_a_fragment_on_a_link_is_not_part_of_the_file_name(
    tmp_path: Path, fake: FakeBlogs, uploads: list[Path]
) -> None:
    folder = _write_post(tmp_path, content="[guide](guide.md#section) [q](<guide.md?v=1#a>)")
    (folder / "guide.md").write_text("# Guide", encoding="utf-8")
    assert load_post(folder).errors == []

    assert _upload(tmp_path).exit_code == 0

    base = "${UNITYSVC_S3_BASE_URL}/key-guide.md"
    assert fake.calls[0][1]["content"] == f"[guide]({base}#section) [q](<{base}?v=1#a>)"


def test_code_is_not_scanned_for_references(tmp_path: Path, fake: FakeBlogs, uploads: list[Path]) -> None:
    folder = _write_post(tmp_path, content="`![a](nope.png)`\n```\n![a](nope.png)\n```\n![b](real.png)")
    (folder / "real.png").write_bytes(b"png")

    assert _upload(tmp_path).exit_code == 0

    assert fake.calls[0][1]["content"].count("nope.png") == 2
    assert [path.name for path in uploads] == ["real.png"]


@pytest.mark.parametrize("name", ["content.md", "post.json"])
def test_a_post_file_that_points_outside_the_folder_is_never_read(
    tmp_path: Path, fake: FakeBlogs, uploads: list[Path], name: str
) -> None:
    """A symlinked ``content.md`` must not send whatever it points at as the post."""
    folder = _write_post(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text(
        json.dumps({"slug": "my-post", "title": "Not this post at all"}) if name == "post.json" else "private notes",
        encoding="utf-8",
    )
    (folder / name).unlink()
    try:
        (folder / name).symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not available here")

    assert any(f"{name} must be a regular file inside" in error for error in load_post(folder).errors)
    result = _upload(tmp_path)

    assert result.exit_code == 1 and "inside the post folder" in result.output
    assert uploads == [] and fake.calls == []


def test_a_missing_post_file_is_still_reported(tmp_path: Path) -> None:
    folder = _write_post(tmp_path)
    (folder / "content.md").unlink()

    assert any("content.md cannot be read" in error for error in load_post(folder).errors)


def test_markdown_destinations_are_read_the_way_markdown_reads_them(
    tmp_path: Path, fake: FakeBlogs, uploads: list[Path]
) -> None:
    content = "\n".join(
        [
            "[open](<my file.png>)",
            "",
            "[see `this`](guide.md)",
            "",
            "![chart][figure]",
            "",
            '[figure]: plot.png  "A title"',
            "",
            "[![nested](inner.png)](outer.png)",
            "",
            "![paren](a\\(1\\).png)",
        ]
    )
    folder = _write_post(tmp_path, content=content)
    for name in ("my file.png", "guide.md", "plot.png", "inner.png", "outer.png", "a(1).png"):
        (folder / name).write_bytes(b"x")
    assert load_post(folder).errors == []

    assert _upload(tmp_path).exit_code == 0

    base = "${UNITYSVC_S3_BASE_URL}/key-"
    assert fake.calls[0][1]["content"] == "\n".join(
        [
            f"[open](<{base}my file.png>)",
            "",
            f"[see `this`]({base}guide.md)",
            "",
            "![chart][figure]",
            "",
            f'[figure]: {base}plot.png  "A title"',
            "",
            f"[![nested]({base}inner.png)]({base}outer.png)",
            "",
            f"![paren]({base}a(1).png)",
        ]
    )
    assert sorted(path.name for path in uploads) == sorted(
        ["my file.png", "guide.md", "plot.png", "inner.png", "outer.png", "a(1).png"]
    )


@pytest.mark.parametrize(
    "content",
    ["[open](<my file.png>)", "[see `this`](gone.md)", "![chart][figure]\n\n[figure]: gone.png", "[x](gone.md#part)"],
)
def test_a_missing_target_is_reported_wherever_the_link_is_written(tmp_path: Path, content: str) -> None:
    errors = load_post(_write_post(tmp_path, content=content)).errors

    assert len(errors) == 1 and "references a missing file" in errors[0], errors


def test_a_definition_that_ends_the_file_without_a_newline(
    tmp_path: Path, fake: FakeBlogs, uploads: list[Path]
) -> None:
    """mistune 3.0 reads such a destination only in block mode."""
    content = "![chart][figure]\n\n[figure]: plot.png"
    folder = _write_post(tmp_path, content=content)
    assert any("missing file: plot.png" in error for error in load_post(folder).errors)
    (folder / "plot.png").write_bytes(b"png")
    assert load_post(folder).errors == []

    assert _upload(tmp_path).exit_code == 0

    assert fake.calls[0][1]["content"] == "![chart][figure]\n\n[figure]: ${UNITYSVC_S3_BASE_URL}/key-plot.png"


CODE_EXAMPLES = {
    "indented": "    ![example](plot.png)",
    "fence-indented-2": "  ```md\n  ![example](plot.png)\n  ```",
    "fence": "```md\n![example](plot.png)\n```",
    "tilde-fence": "~~~\n![example](plot.png)\n~~~",
    "in-list": "- step\n\n  ```md\n  ![example](plot.png)\n  ```",
    "in-quote": "> ```md\n> ![example](plot.png)\n> ```",
    "inline": "`![example](plot.png)`",
    "html": '    <img src="plot.png">',
}


@pytest.mark.parametrize("example", CODE_EXAMPLES.values(), ids=CODE_EXAMPLES.keys())
def test_a_code_example_is_not_a_reference(tmp_path: Path, fake: FakeBlogs, uploads: list[Path], example: str) -> None:
    content = f"Intro.\n\n{example}\n\nOutro.\n"
    folder = _write_post(tmp_path, content=content)

    assert load_post(folder).errors == []  # plot.png is missing, and need not exist
    (folder / "plot.png").write_bytes(b"png")
    assert _upload(tmp_path).exit_code == 0

    assert uploads == []
    assert fake.calls[0][1]["content"] == content


def test_a_real_reference_beside_a_code_example_of_it_is_still_uploaded(
    tmp_path: Path, fake: FakeBlogs, uploads: list[Path]
) -> None:
    folder = _write_post(tmp_path, content="    ![example](plot.png)\n\ntext\n\n![real](plot.png)\n")
    (folder / "plot.png").write_bytes(b"png")

    assert _upload(tmp_path).exit_code == 0

    assert fake.calls[0][1]["content"] == (
        "    ![example](plot.png)\n\ntext\n\n![real](${UNITYSVC_S3_BASE_URL}/key-plot.png)\n"
    )
    assert uploads == [folder / "plot.png"]


def test_a_footnote_is_not_a_reference_definition(tmp_path: Path) -> None:
    content = "A claim.[^1]\n\n[^1]: nothing.png is not a file\n"

    assert load_post(_write_post(tmp_path, content=content)).errors == []


def test_the_client_calls_the_seller_blog_routes() -> None:
    """The facade against the generated client: paths and verbs."""
    seen: list[tuple[str, str]] = []
    post = {
        "id": "6c55d6d9-0000-4000-8000-00000000d6d9",
        "title": "A title",
        "slug": "a-post",
        "author_name": "Me",
        "status": "pending",
        "created_at": "2026-12-20T00:00:00Z",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path))
        if request.method == "DELETE":
            return httpx.Response(204)
        if request.method == "GET" and request.url.path.endswith("/blog"):
            return httpx.Response(200, json={"data": [post], "count": 1})
        return httpx.Response(201 if request.url.path.endswith("/blog") else 200, json=post)

    client = Client(api_key="k", base_url="http://test/v1/seller")
    client._client.set_httpx_client(
        httpx.Client(base_url="http://test/v1/seller", transport=httpx.MockTransport(handler))
    )

    client.blogs.list(status="pending")
    client.blogs.create({"title": "A title", "slug": "a-post", "content": "x"})
    client.blogs.update(post["id"], {"content": "y"})
    assert client.blogs.submit(post["id"]).status == "pending"
    client.blogs.delete(post["id"])

    one = f"/v1/seller/blog/{post['id']}"
    assert seen == [
        ("GET", "/v1/seller/blog"),
        ("POST", "/v1/seller/blog"),
        ("PATCH", one),
        ("POST", f"{one}/submit"),
        ("DELETE", one),
    ]
