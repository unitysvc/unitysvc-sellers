"""``usvc seller rooms`` — rooms the account can reach, their messages and settings.

Mirrors :class:`unitysvc_sellers.arooms.AsyncRooms`. ``ROOM`` is a room id or one of
the account's handles (``me``, ``helpdesk``, or a room's own handle):

- ``usvc seller rooms list [--kind K] [--enrollment ID] [--service ID]``
- ``usvc seller rooms show ROOM [--after N] [--limit N]``   — the room and its messages
- ``usvc seller rooms post ROOM [TEXT] [--attach PATH ...] [--title T] [--id KEY]``
- ``usvc seller rooms members ROOM``
- ``usvc seller rooms set ROOM [--name] [--description] [--retention S] [--status S]``
- ``usvc seller rooms delivery ROOM`` — your connectors for the room
- ``usvc seller rooms connector-add|connector-set ROOM NAME [--notify P] [--email P] [--post P]``
- ``usvc seller rooms connector-rm ROOM NAME``
- ``usvc seller rooms invite ROOM [--role R] [--max-uses N] [--expires-in-days N] [--note T]``
- ``usvc seller rooms invitations ROOM [--all]`` / ``revoke ROOM CODE_ID``
- ``usvc seller rooms join CODE`` / ``leave ROOM``
- ``usvc seller rooms chat [ROOM] [--enrollment ID] [--service ID] [--join CODE]`` — interactive

What the account may do is decided by the server from its role in the room.

Room names, descriptions and messages are user content: they are printed as
literal text, never as Rich markup, and ``--format json`` writes plain JSON to
stdout.
"""

from __future__ import annotations

import json
from typing import Any

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table
from rich.text import Text

from ._helpers import (
    api_key_option,
    async_client,
    base_url_option,
    model_to_dict,
    run_async,
)

console = Console()

app = typer.Typer(help="Rooms: list, read, post, settings, delivery connectors and invitations.")


def _print_json(value: Any) -> None:
    """Plain JSON on stdout: no wrapping, no markup, safe to pipe and parse."""
    typer.echo(json.dumps(value, indent=2, default=str))


def _literal(value: Any) -> Text:
    """User content as a table cell, never interpreted as markup."""
    return Text("" if value is None else str(value))


def _rooms_table(rooms: list[dict[str, Any]]) -> None:
    table = Table(title="Rooms")
    for column, style in (("ID", "dim"), ("Kind", ""), ("Name", "bold"), ("Handle", ""), ("Role", ""), ("Status", "")):
        table.add_column(column, style=style or None)
    for room in rooms:
        table.add_row(*(_literal(room.get(key)) for key in ("id", "kind", "name", "handle", "role", "status")))
    console.print(table)


@app.command("list")
def list_rooms(
    kind: str | None = typer.Option(None, "--kind", help="Only rooms of this kind (chat, me, helpdesk)."),
    enrollment: str | None = typer.Option(None, "--enrollment", help="Only rooms of this enrollment."),
    service: str | None = typer.Option(None, "--service", help="Only rooms of this service (not its enrollments')."),
    output_format: str = typer.Option("table", "--format", "-f", help="Output format: table | json."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """List the rooms the account can reach, most recently active first."""

    async def _impl() -> list[dict[str, Any]]:
        async with async_client(api_key, base_url) as client:
            listed = await client.rooms.list(kind=kind, enrollment=enrollment, service=service)
            return [model_to_dict(room) for room in listed.data]

    rooms = run_async(_impl(), error_prefix="Failed to list rooms")
    if output_format == "json":
        _print_json(rooms)
    elif not rooms:
        console.print("[dim]No rooms found[/dim]")
    else:
        _rooms_table(rooms)


@app.command("show")
def show_room(
    room: str = typer.Argument(..., help="Room id or handle."),
    after: int | None = typer.Option(None, "--after", help="Resume after this offset (a previous page's next)."),
    limit: int = typer.Option(50, "--limit", help="Messages per page (at most 200)."),
    output_format: str = typer.Option("table", "--format", "-f", help="Output format: table | json."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Show a room and its messages, oldest first."""

    async def _impl() -> dict[str, Any]:
        async with async_client(api_key, base_url) as client:
            return model_to_dict(await client.rooms.get(room, after=after, limit=limit))

    view = run_async(_impl(), error_prefix="Failed to show room")
    if output_format == "json":
        _print_json(view)
        return
    console.print(
        f"[bold]{escape(str(view.get('name', '')))}[/bold]  "
        f"({escape(str(view.get('kind', '')))}, you are {escape(str(view.get('role', '')))})"
    )
    if view.get("description"):
        console.print(Text(str(view["description"])))
    messages = (view.get("messages") or {}).get("data") or []
    for message in messages:
        line = Text()
        line.append(f"{message.get('offset', '')} {message.get('sent_at', '')} ", style="dim")
        line.append(str(message.get("sender_name", "")), style="bold")
        line.append(f": {message.get('body', '')}")
        console.print(line)
    if not messages:
        console.print("[dim]No messages[/dim]")
    next_offset = (view.get("messages") or {}).get("next")
    if next_offset is not None:
        console.print(f"[dim]next: --after {next_offset}[/dim]")


@app.command("post")
def post_message(
    room: str = typer.Argument(..., help="Room id or handle."),
    text: str = typer.Argument("", help="Message body (optional with --attach)."),
    attach: list[str] | None = typer.Option(
        None, "--attach", "-a", help="A file to attach (stored 7 days) or an http(s) URL. Repeatable."
    ),
    title: str | None = typer.Option(None, "--title", help="Optional title."),
    client_message_id: str | None = typer.Option(
        None, "--id", help="Idempotency key: retrying with the same key posts once."
    ),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Post a message to a room, with files if you like."""
    if not text.strip() and not attach:
        console.print("[red]✗[/red] Give a message, --attach a file, or both")
        raise typer.Exit(code=1)
    message: dict[str, Any] = {}
    if attach:
        from unitysvc.attachments import check_content, prepare

        try:
            message["attachments"] = prepare(attach)
            check_content(text, message["attachments"])
        except ValueError as exc:
            console.print(f"[red]✗[/red] {escape(str(exc))}")
            raise typer.Exit(code=1) from exc
    if title is not None:
        message["title"] = title
    if client_message_id is not None:
        message["client_message_id"] = client_message_id

    async def _impl() -> dict[str, Any]:
        async with async_client(api_key, base_url) as client:
            return model_to_dict(await client.rooms.post(room, body=text, **message))

    posted = run_async(_impl(), error_prefix="Failed to post")
    console.print(
        f"[green]✓[/green] Posted to {escape(str(posted.get('room_id', room)))} at offset {posted.get('offset', '')}"
    )


@app.command("members")
def list_members(
    room: str = typer.Argument(..., help="Room id or handle."),
    output_format: str = typer.Option("table", "--format", "-f", help="Output format: table | json."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """List the room's members and their roles."""

    async def _impl() -> list[dict[str, Any]]:
        async with async_client(api_key, base_url) as client:
            return [model_to_dict(m) for m in (await client.rooms.members(room)).data]

    members = run_async(_impl(), error_prefix="Failed to list members")
    if output_format == "json":
        _print_json(members)
        return
    table = Table(title="Members")
    for column in ("Name", "Handle", "Account", "Role", "Joined"):
        table.add_column(column)
    for m in members:
        handle = m.get("handle")
        table.add_row(
            _literal(m.get("name")),
            _literal(f"@{handle}") if handle else "",
            *(_literal(m.get(key)) for key in ("account_type", "role", "joined_at")),
        )
    console.print(table)


@app.command("set")
def set_room(
    room: str = typer.Argument(..., help="Room id or handle."),
    name: str | None = typer.Option(None, "--name", help="New room name."),
    description: str | None = typer.Option(None, "--description", help="Markdown description; '' clears it."),
    retention: int | None = typer.Option(None, "--retention", help="Seconds to keep messages (0 = don't store)."),
    status: str | None = typer.Option(None, "--status", help="active | readonly (only owner and moderators post)."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Change the room's settings (owner only)."""
    settings: dict[str, Any] = {
        key: value
        for key, value in (
            ("name", name),
            ("description", description),
            ("retention_seconds", retention),
            ("status", status),
        )
        if value is not None
    }
    if not settings:
        console.print("[yellow]Nothing to change[/yellow]")
        raise typer.Exit(code=1)

    async def _impl() -> dict[str, Any]:
        async with async_client(api_key, base_url) as client:
            return model_to_dict(await client.rooms.update(room, **settings))

    updated = run_async(_impl(), error_prefix="Failed to change the room")
    console.print(f"[green]✓[/green] Updated {escape(str(updated.get('name', room)))}")


@app.command("delivery")
def delivery(
    room: str = typer.Argument(..., help="Room id or handle."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Show how this room reaches you: your connectors and their services."""

    async def _impl() -> dict[str, Any]:
        async with async_client(api_key, base_url) as client:
            return model_to_dict(await client.rooms.delivery(room))

    _print_json(run_async(_impl(), error_prefix="Failed to read delivery"))


def _channels(notify: str | None, email: str | None, post: str | None) -> dict[str, str | None]:
    """Channel options given on the command line; ``off`` turns a channel off."""
    given = {"notify": notify, "email": email, "post": post}
    return {name: (None if value == "off" else value) for name, value in given.items() if value is not None}


@app.command("connector-add")
def connector_add(
    room: str = typer.Argument(..., help="Room id or handle."),
    name: str = typer.Argument(..., help="Connector name."),
    notify: str | None = typer.Option(None, "--notify", help="A notify service path, or off."),
    email: str | None = typer.Option(None, "--email", help="An email service path, or off."),
    post: str | None = typer.Option(None, "--post", help="A post service path, or off."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Add a named delivery connector to this room."""

    async def _impl() -> dict[str, Any]:
        async with async_client(api_key, base_url) as client:
            return model_to_dict(await client.rooms.add_connector(room, name, **_channels(notify, email, post)))

    _print_json(run_async(_impl(), error_prefix="Failed to add the connector"))


@app.command("connector-set")
def connector_set(
    room: str = typer.Argument(..., help="Room id or handle."),
    name: str = typer.Argument(..., help="Connector name."),
    notify: str | None = typer.Option(None, "--notify", help="A notify service path, or off."),
    email: str | None = typer.Option(None, "--email", help="An email service path, or off."),
    post: str | None = typer.Option(None, "--post", help="A post service path, or off."),
    default: bool | None = typer.Option(None, "--default/--no-default", help="Make it the default connector."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Change a connector's services. Omitted options stay unchanged."""
    settings: dict[str, Any] = _channels(notify, email, post)
    if default is not None:
        settings["default"] = default
    if not settings:
        console.print("[yellow]Nothing to change[/yellow]")
        raise typer.Exit(code=1)

    async def _impl() -> dict[str, Any]:
        async with async_client(api_key, base_url) as client:
            return model_to_dict(await client.rooms.update_connector(room, name, **settings))

    _print_json(run_async(_impl(), error_prefix="Failed to change the connector"))


@app.command("connector-rm")
def connector_rm(
    room: str = typer.Argument(..., help="Room id or handle."),
    name: str = typer.Argument(..., help="Connector name."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Remove a connector from this room."""

    async def _impl() -> dict[str, Any]:
        async with async_client(api_key, base_url) as client:
            return model_to_dict(await client.rooms.delete_connector(room, name))

    _print_json(run_async(_impl(), error_prefix="Failed to remove the connector"))


@app.command("invite")
def invite(
    room: str = typer.Argument(..., help="Room id or handle."),
    role: str = typer.Option("member", "--role", help="readonly | member | moderator."),
    max_uses: int | None = typer.Option(None, "--max-uses", help="Uses before the code stops working."),
    expires_in_days: int | None = typer.Option(None, "--expires-in-days", help="Defaults to 7 days."),
    note: str | None = typer.Option(None, "--note", help="A note for yourself."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Create an invitation code for the room."""
    options = {
        key: value
        for key, value in (("max_uses", max_uses), ("expires_in_days", expires_in_days), ("note", note))
        if value is not None
    }

    async def _impl() -> dict[str, Any]:
        async with async_client(api_key, base_url) as client:
            return model_to_dict(await client.rooms.create_invitation(room, role=role, **options))

    code = run_async(_impl(), error_prefix="Failed to create the invitation")
    console.print(
        f"[green]✓[/green] Invitation code [bold]{escape(str(code.get('token', '')))}[/bold] "
        f"({escape(str(code.get('role', '')))})"
    )


@app.command("invitations")
def invitations(
    room: str = typer.Argument(..., help="Room id or handle."),
    include_inactive: bool = typer.Option(False, "--all", help="Include used-up, expired and revoked codes."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """List the room's invitation codes."""

    async def _impl() -> list[dict[str, Any]]:
        async with async_client(api_key, base_url) as client:
            listed = await client.rooms.invitations(room, include_inactive=include_inactive)
            return [model_to_dict(c) for c in listed.data]

    _print_json(run_async(_impl(), error_prefix="Failed to list invitations"))


@app.command("revoke")
def revoke(
    room: str = typer.Argument(..., help="Room id or handle."),
    code_id: str = typer.Argument(..., help="Invitation code id (from invitations)."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Revoke an invitation code."""

    async def _impl() -> dict[str, Any]:
        async with async_client(api_key, base_url) as client:
            return model_to_dict(await client.rooms.revoke_invitation(room, code_id))

    run_async(_impl(), error_prefix="Failed to revoke the invitation")
    console.print(f"[green]✓[/green] Revoked {escape(code_id)}")


@app.command("join")
def join(
    code: str = typer.Argument(..., help="Invitation code."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Join a room with an invitation code."""

    async def _impl() -> dict[str, Any]:
        async with async_client(api_key, base_url) as client:
            return model_to_dict(await client.rooms.join(code))

    joined = run_async(_impl(), error_prefix="Failed to join")
    console.print(
        f"[green]✓[/green] Joined {escape(str(joined.get('name', '')))} as @{escape(str(joined.get('handle', '')))}"
    )


@app.command("leave")
def leave(
    room: str = typer.Argument(..., help="Room id or handle."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation prompt."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Leave a room you joined (chat rooms; the owner can't leave)."""
    if not yes and not typer.confirm(f"Leave room '{room}'?"):
        console.print("[yellow]Cancelled[/yellow]")
        raise typer.Exit(code=0)

    async def _impl() -> None:
        async with async_client(api_key, base_url) as client:
            await client.rooms.leave(room)

    run_async(_impl(), error_prefix="Failed to leave")
    console.print(f"[green]✓[/green] Left {escape(room)}")


@app.command("chat")
def chat(
    room: str | None = typer.Argument(None, help="Room id, @handle or name prefix; default: most recently active."),
    enrollment: str | None = typer.Option(None, "--enrollment", help="Open this enrollment's room."),
    service: str | None = typer.Option(None, "--service", help="Open this service's room."),
    join_code: str | None = typer.Option(None, "--join", help="Redeem an invitation code, then open its room."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Chat in a room interactively: live messages, posting and switching rooms.

    Needs prompt_toolkit (unitysvc-py's chat extra) and a key with api:rooms
    read and write. Type /help inside the chat for commands.
    """
    from unitysvc.commands.rooms import run_chat_command

    filters = {key: value for key, value in (("enrollment", enrollment), ("service", service)) if value}
    run_chat_command(lambda: async_client(api_key, base_url), room, filters=filters, join_code=join_code)
