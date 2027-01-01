"""``usvc seller templates`` — browse service templates and upload your own.

``list`` the active system templates and ``show`` one's parameter schema, so you
know which param files under ``specs/`` can be uploaded through backend
instantiation. ``upload`` publishes local template folders without any service.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from ..client import DEFAULT_SELLER_API_URL, ENV_SELLER_API_KEY, ENV_SELLER_API_URL, Client
from ..local_templates import TEMPLATE_ID_FILE, TemplateResolver, read_parameter_schema
from ..params_render import check_template_dir
from ..template_files import prepare_template, store_files
from ..upload import _upload_attachment
from ..utils import is_production
from ._helpers import (
    api_key_option,
    async_client,
    base_url_option,
    model_list,
    model_to_dict,
    run_async,
)

console = Console()

app = typer.Typer(
    help="Browse the system service-template catalog (list, show) and upload your own templates.",
)


async def _resolve_template(client, name_or_id: str) -> dict[str, Any]:
    """Find an active template by exact name or partial UUID prefix."""
    templates = model_list(await client.templates.list(limit=500))
    for t in templates:
        if t.get("name") == name_or_id:
            return t
    matches = [t for t in templates if str(t.get("id", "")).startswith(name_or_id)]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        console.print(f"[red]Error:[/red] Ambiguous template prefix '{name_or_id}' matches {len(matches)} templates")
        raise typer.Exit(code=1)
    console.print(f"[red]Error:[/red] Template '{name_or_id}' not found")
    raise typer.Exit(code=1)


@app.command("list")
def list_templates(
    output_format: str = typer.Option("table", "--format", "-f", help="Output format: table | json."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """List the active system templates you can instantiate."""

    async def _impl():
        async with async_client(api_key, base_url) as client:
            return model_list(await client.templates.list(limit=500))

    templates = run_async(_impl(), error_prefix="Failed to list templates")

    if not templates:
        console.print("[dim]No templates available[/dim]")
        return
    if output_format == "json":
        console.print(json.dumps(templates, indent=2, default=str))
        return

    table = Table(title="Service Templates")
    table.add_column("Name", style="bold")
    table.add_column("Version")
    table.add_column("Type")
    table.add_column("Pool")
    table.add_column("ID", style="dim")
    for t in templates:
        pool = t.get("pool_name")
        table.add_row(
            t.get("name", ""),
            str(t.get("version", "")),
            str(t.get("service_type", "")),
            f"/p/{pool}" if pool else "",
            str(t.get("id", ""))[:8],
        )
    console.print(table)


@app.command("show")
def show_template(
    name_or_id: str = typer.Argument(..., help="Template name or partial UUID."),
    output_format: str = typer.Option("table", "--format", "-f", help="Output format: table | json."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Show a template's metadata and its parameter schema."""

    async def _impl():
        async with async_client(api_key, base_url) as client:
            stub = await _resolve_template(client, name_or_id)
            return model_to_dict(await client.templates.get(stub["id"]))

    tpl = run_async(_impl(), error_prefix="Failed to show template")

    if output_format == "json":
        console.print(json.dumps(tpl, indent=2, default=str))
        return

    console.print(f"\n[bold]{tpl.get('display_name') or tpl.get('name', '?')}[/bold]")
    if tpl.get("description"):
        console.print(f"  {tpl['description']}")
    console.print()
    meta = Table(show_header=False, box=None, padding=(0, 2))
    meta.add_column("Field", style="cyan")
    meta.add_column("Value")
    for key in ("id", "name", "version", "service_type", "pool_name"):
        if tpl.get(key) is not None:
            meta.add_row(key, str(tpl[key]))
    console.print(meta)

    props = (tpl.get("parameter_schema") or {}).get("properties") or {}
    if props:
        console.print("\n[bold]Parameters[/bold] (use --param key=value)")
        ptable = Table()
        ptable.add_column("Parameter", style="bold")
        ptable.add_column("Type")
        ptable.add_column("Default")
        ptable.add_column("Description")
        for key, prop in props.items():
            secret = " [dim](secret name)[/dim]" if prop.get("format") == "secret" else ""
            ptable.add_row(
                key + secret,
                str(prop.get("type", "")),
                str(prop.get("default", "")),
                prop.get("description", ""),
            )
        console.print(ptable)
    console.print(
        "\n[dim]Create a service from this template with[/dim] [cyan]usvc seller specs upload[/cyan][dim].[/dim]"
    )


@app.command("upload")
def upload_templates(
    directories: list[Path] = typer.Argument(..., metavar="DIR...", help="Template folders to publish."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Publish local templates without creating any service.

    Each DIR holds provider.json, offering.json.j2, listing.json.j2 and
    parameter_schema.json. The template is named after its folder (a folder
    called "templates": the name in its template_id.json, else "default"), the
    local files it names are stored, and its id is written to
    DIR/template_id.json. Every DIR is checked first; if one is refused,
    nothing is uploaded.
    """
    resolved_key = api_key or os.environ.get(ENV_SELLER_API_KEY)
    if not resolved_key:
        console.print(f"[red]✗[/red] Missing seller API key. Set ${ENV_SELLER_API_KEY} or pass --api-key.")
        raise typer.Exit(code=1)
    resolved_url = base_url or os.environ.get(ENV_SELLER_API_URL) or DEFAULT_SELLER_API_URL

    folders = list(dict.fromkeys(d.resolve() for d in directories))
    problems: list[str] = []
    names: dict[str, Path] = {}
    for folder in folders:
        if not folder.is_dir():
            problems.append(f"{folder}: not a directory")
            continue
        try:
            errors = check_template_dir(folder)
            identity = folder / TEMPLATE_ID_FILE
            recorded = json.loads(identity.read_text(encoding="utf-8")) if identity.is_file() else {}
            if not isinstance(recorded, dict):
                errors.append(f"{TEMPLATE_ID_FILE}: must be a JSON object")
        except (OSError, ValueError) as exc:
            errors, recorded = [str(exc)], {}
        problems.extend(f"{folder}: {e}" for e in errors)
        if errors:
            continue
        name = str(recorded.get("name") or "default") if folder.name == "templates" else folder.name
        if name in names:
            problems.append(f"{folder}: same template name {name!r} as {names[name]}")
        names[name] = folder
    if problems:
        for problem in problems:
            console.print(f"[red]✗[/red] {escape(problem)}", soft_wrap=True)
        console.print("Nothing was uploaded.")
        raise typer.Exit(code=1)

    failed = False
    stored_keys: dict[str, str] = {}
    with Client(api_key=resolved_key, base_url=resolved_url) as client:
        templates = TemplateResolver(client, authoritative=is_production(resolved_url))
        for name, folder in names.items():
            created = len(templates.created)
            try:
                prepared = prepare_template(folder, read_parameter_schema(folder))
                stored = store_files(
                    prepared.attachments, lambda attachment: _upload_attachment(client, attachment), stored_keys
                )
                published = templates.publish(folder, prepared, stored, is_root=folder.name == "templates")
            except Exception as exc:  # each folder reports its own failure
                failed = True
                console.print(f"[red]✗[/red] {escape(name)}: {escape(str(exc))}", soft_wrap=True)
                continue
            new = templates.created[created:]
            state = f"new version {new[0][1]}" if new else "unchanged"
            console.print(f"[green]✓[/green] {escape(name)} {published.id} ({escape(state)})", soft_wrap=True)
    if failed:
        raise typer.Exit(code=1)
