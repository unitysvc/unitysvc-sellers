"""``usvc seller blogs``: draft blog posts and submit them for publishing.

- ``usvc seller blogs validate [-d PATH]``      — check post folders offline
- ``usvc seller blogs upload [-d PATH] [--submit]`` — create or update drafts
- ``usvc seller blogs submit SLUG``             — hand a draft to UnitySVC staff
- ``usvc seller blogs list [--status S]`` / ``show SLUG`` / ``delete SLUG``

Only UnitySVC staff publish, reject or archive a post. Titles and content are
user content: they are printed as literal text, never as Rich markup.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import Any

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table
from rich.text import Text

from ..aclient import AsyncClient
from ..blog_folders import (
    BlogPostSource,
    changed_since,
    escape_destination,
    find_post_folders,
    load_post,
    reference_suffix,
    referenced_assets,
    rewrite_references,
)
from ..since import SinceError
from ..storage import _upload_one
from ._helpers import api_key_option, async_client, base_url_option, model_to_dict, run_async

console = Console()

app = typer.Typer(help="Blog posts: draft them, submit them, and UnitySVC staff publish them.")

_PLACEHOLDER = "${UNITYSVC_S3_BASE_URL}/"


def _data_path_option() -> Any:
    return typer.Option(None, "--data-path", "-d", help="A post folder, or a directory holding blogs/<slug>/.")


def _state(post: dict[str, Any]) -> str:
    revision = post.get("revision_status")
    return f"{post.get('status')}, revision {revision}" if revision else str(post.get("status"))


def _to_json(value: Any) -> str:
    return json.dumps(value, indent=2, default=str)


def _load_or_exit(data_path: Path | None) -> list[BlogPostSource]:
    root = (data_path or Path.cwd()).resolve()
    if not root.exists():
        console.print(f"[red]✗[/red] Path not found: {escape(str(root))}")
        raise typer.Exit(code=1)
    sources = [load_post(folder) for folder in find_post_folders(root)]
    if not sources:
        console.print(f"[yellow]No blog posts found under {escape(str(root))}[/yellow] (expected blogs/<slug>/)")
        raise typer.Exit(code=0)
    broken = [source for source in sources if source.errors]
    for source in broken:
        for error in source.errors:
            console.print(f"[red]✗[/red] {escape(source.folder.name)}: {escape(error)}")
    if broken:
        raise typer.Exit(code=1)
    return sources


@app.command("validate")
def validate_blogs(data_path: Path | None = _data_path_option()) -> None:
    """Check blog post folders offline; no API key needed."""
    sources = _load_or_exit(data_path)
    console.print(f"[green]✓[/green] {len(sources)} post(s) valid")


async def _find(client: AsyncClient, slug: str) -> dict[str, Any] | None:
    rows = (await client.blogs.list(slug=slug, limit=1)).data
    return model_to_dict(rows[0]) if rows else None


async def upload_post(client: AsyncClient, source: BlogPostSource, submit: bool = False) -> dict[str, Any]:
    """Create or update the draft for one folder, matched by slug.

    Local figures and a local banner are uploaded first, and only files inside the post folder:
    anything else a post references stops the upload before a byte is sent. Every authored field
    is sent, so removing an excerpt or tags removes them from the draft too.
    """
    assets, errors = referenced_assets(source.folder, source.content)
    if errors:
        raise ValueError("; ".join(errors))
    keys = {path: _upload_one(client._client, path) for path in set(assets.values())}
    content = rewrite_references(
        source.content,
        {ref: f"{_PLACEHOLDER}{keys[path]}{escape_destination(reference_suffix(ref))}" for ref, path in assets.items()},
    )
    body: dict[str, Any] = {
        "title": source.post["title"],
        "content": content,
        "excerpt": source.post.get("excerpt"),
        "tags": source.post.get("tags"),
    }
    if isinstance(source.banner, Path):
        body["banner"] = _PLACEHOLDER + _upload_one(client._client, source.banner)
    elif source.banner:
        body["banner"] = source.banner

    existing = await _find(client, source.slug)
    if existing is None:
        post = model_to_dict(await client.blogs.create({**body, "slug": source.slug}))
    else:
        post = model_to_dict(await client.blogs.update(str(existing["id"]), body))
    if submit and "draft" in (post.get("status"), post.get("revision_status")):
        post = model_to_dict(await client.blogs.submit(str(post["id"])))
    return post


@app.command("upload")
def upload_blogs(
    data_path: Path | None = _data_path_option(),
    submit: bool = typer.Option(False, "--submit", help="Also submit what was uploaded for publishing."),
    dryrun: bool = typer.Option(False, "--dryrun", help="Check the folders without uploading."),
    since: str | None = typer.Option(
        None, "--since", help="Upload only posts changed since the current branch left REF, e.g. origin/main."
    ),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Create or update drafts from blog post folders, matched by slug.

    Uploading never publishes. A new post is a draft, and changes to a
    published post are a draft revision that readers do not see. Preview it,
    submit it, and UnitySVC staff publish or reject it.
    """
    sources = _load_or_exit(data_path)
    if since is not None:
        root = (data_path or Path.cwd()).resolve()
        try:
            sources = changed_since(since, sources, root)
        except SinceError as exc:
            console.print(f"[red]✗[/red] {escape(str(exc))}")
            raise typer.Exit(code=1) from exc
        if not sources:
            console.print(f"No blog posts changed since {escape(since)}")
            return
    if dryrun:
        console.print(f"[yellow]Dry run:[/yellow] {len(sources)} post(s) valid, nothing uploaded")
        return

    async def _impl() -> int:
        failed = 0
        async with async_client(api_key, base_url) as client:
            for source in sources:
                try:
                    post = await upload_post(client, source, submit)
                except Exception as exc:  # noqa: BLE001 — report every post, then fail
                    failed += 1
                    console.print(f"[red]✗[/red] {escape(source.slug)}: {escape(str(exc) or type(exc).__name__)}")
                else:
                    console.print(f"[green]✓[/green] {escape(source.slug)}: {_state(post)}")
        return failed

    if run_async(_impl(), error_prefix="Failed to upload blog posts"):
        raise typer.Exit(code=1)


def _on_post(
    slug: str,
    action: Callable[[AsyncClient, str], Coroutine[Any, Any, Any]],
    *,
    api_key: str | None,
    base_url: str,
    error_prefix: str,
) -> Any:
    async def _impl() -> Any:
        async with async_client(api_key, base_url) as client:
            post = await _find(client, slug)
            if post is None:
                raise ValueError(f"no blog post with slug {slug!r}")
            return await action(client, str(post["id"]))

    return run_async(_impl(), error_prefix=error_prefix)


@app.command("submit")
def submit_blog(
    slug: str = typer.Argument(..., help="The post's slug."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Submit a draft, or a draft revision, for UnitySVC staff to publish."""
    post = model_to_dict(
        _on_post(
            slug,
            lambda client, post_id: client.blogs.submit(post_id),
            api_key=api_key,
            base_url=base_url,
            error_prefix="Failed to submit",
        )
    )
    console.print(f"[green]✓[/green] {escape(slug)}: {_state(post)}")


@app.command("list")
def list_blogs(
    status: str | None = typer.Option(None, "--status", "-s", help="draft, pending, published or archived."),
    skip: int = typer.Option(0, "--skip"),
    limit: int = typer.Option(20, "--limit", help="At most 100."),
    output_format: str = typer.Option("table", "--format", "-f", help="Output format: table | json."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """List your blog posts."""

    async def _impl() -> list[dict[str, Any]]:
        async with async_client(api_key, base_url) as client:
            page = await client.blogs.list(status=status, skip=skip, limit=limit)
            return [model_to_dict(post) for post in page.data]

    posts = run_async(_impl(), error_prefix="Failed to list blog posts")
    if output_format == "json":
        typer.echo(_to_json(posts))
        return
    table = Table(title="Blog posts")
    for column in ("Slug", "Title", "Status"):
        table.add_column(column)
    for post in posts:
        table.add_row(Text(str(post.get("slug"))), Text(str(post.get("title"))), _state(post))
    console.print(table)


@app.command("show")
def show_blog(
    slug: str = typer.Argument(..., help="The post's slug."),
    published: bool = typer.Option(False, "--published", help="Show the live version, not the unpublished revision."),
    output_format: str = typer.Option("text", "--format", "-f", help="Output format: text | json."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Show one post with its content."""
    post = model_to_dict(
        _on_post(
            slug,
            lambda client, post_id: client.blogs.get(post_id, preview=not published),
            api_key=api_key,
            base_url=base_url,
            error_prefix="Failed to show",
        )
    )
    if output_format == "json":
        typer.echo(_to_json(post))
        return
    typer.echo(f"{post.get('title')}\n{_state(post)}\n\n{post.get('content') or ''}")


@app.command("delete")
def delete_blog(
    slug: str = typer.Argument(..., help="The post's slug."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Do not ask for confirmation."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Delete a post that has not been published."""
    if not yes:
        typer.confirm(f"Delete {slug!r} permanently?", abort=True)
    _on_post(
        slug,
        lambda client, post_id: client.blogs.delete(post_id),
        api_key=api_key,
        base_url=base_url,
        error_prefix="Failed to delete",
    )
    console.print(f"[green]✓[/green] deleted {escape(slug)}")
