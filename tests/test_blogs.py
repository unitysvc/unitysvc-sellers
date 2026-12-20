"""``usvc seller blogs``: folders are checked offline, uploads are matched by
slug and never publish."""

from __future__ import annotations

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
