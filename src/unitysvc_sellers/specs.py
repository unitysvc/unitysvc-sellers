"""specs command group - local operations on the flat specs/ layout."""

import json
import tempfile
from pathlib import Path
from typing import Any

import typer
from rich.console import Console
from rich.syntax import Syntax
from rich.table import Table

from . import _cli_upload as upload_cmd
from . import example, format_data, package_commands, populate, schema_proposal, specs_layout
from . import list as list_cmd
from .client import Client
from .commands._helpers import api_key_option, base_url_option
from .expand_inplace import expand_in_place
from .expand_output import ExpandError, write_expansion
from .local_templates import TemplateResolver, declared_parameters
from .params_render import (
    ParamRenderError,
    _resolve_template_dir_or_none,
    expand_param_file,
    expand_service_folder,
    is_param_file,
    load_param_data,
    materialized_param_specs,
    service_name_for_param,
)
from .pooled_services import (
    find_pooled_service_folders,
    load_member_template,
    read_pooled_service_id,
)
from .utils import (
    MEMBER_SERVICES_DIRNAMES,
    find_files_by_pattern,
    load_data_file,
    member_services_index,
    read_service_id,
)

app = typer.Typer(help="Local operations on the flat specs/ layout (validate, format, pack, upload, test, etc.)")
console = Console()


def _system_expand_root(param_file: Path) -> Path:
    """Return the persistent inspection root for either param-file layout."""
    index = member_services_index(param_file.parts)
    if index is not None:
        platform_root = param_file.parents[len(param_file.parents) - 1 - index]
        return platform_root.parent / "expanded"
    return param_file.parents[2] / "expanded"


def _expand_system_param_file(
    client: Client,
    param_file: Path,
    *,
    output_dir: Path | None,
    flat: bool,
    force: bool = False,
) -> Path:
    """Write a server-rendered system template into the inspection tree.

    System template bodies intentionally never leave the platform. Previewing
    through ``/services/from-template/render`` gives ``specs expand`` the same
    rendered provider/offering/listing content without creating an ingest task.
    """
    rendered = _preview_system_param_file(client, param_file)
    service_name = service_name_for_param(param_file)
    expanded_root = Path(output_dir) if output_dir is not None else _system_expand_root(param_file)
    folder = expanded_root if flat else expanded_root / service_name
    if output_dir is None and expanded_root.is_symlink():
        raise ParamRenderError(f"{expanded_root} is a symlink; nothing was written.")
    with tempfile.TemporaryDirectory() as tmp:
        for kind, body in rendered.items():
            (Path(tmp) / f"{kind}.json").write_text(json.dumps(body, indent=2, sort_keys=True) + "\n")
        write_expansion(Path(tmp), folder, expanded_root, force=force)
    return folder


def _preview_system_param_file(client: Client, param_file: Path) -> dict[str, dict[str, Any]]:
    """The provider, offering and listing the platform renders for a param file."""
    data = load_param_data(param_file)
    template_ref = data.get("template")
    if not isinstance(template_ref, str) or not template_ref:
        raise ParamRenderError(f"{param_file}: system-template param file must include 'template'.")
    parameters = data.get("parameters") or {}
    if not isinstance(parameters, dict):
        raise ParamRenderError(f"{param_file}: parameters must be a JSON object.")

    service_name = service_name_for_param(param_file)
    template = TemplateResolver(client).resolve(template_ref)
    if "/" in template_ref:
        parameters = declared_parameters(template.parameter_schema, service_name, parameters)
    rendered = client.services.render_from_template(template.id, parameters=parameters)
    documents: dict[str, dict[str, Any]] = {}
    for kind in ("provider", "offering", "listing"):
        body = rendered.get(f"{kind}_data")
        if not isinstance(body, dict):
            raise ParamRenderError(f"System template preview returned no {kind}_data object.")
        documents[kind] = body
    return documents


@app.callback()
def _expand_params(ctx: typer.Context) -> None:
    """Reading service files is the same whether they're written directly or
    expanded from a template.

    Before any *read* command runs, render the repo's local param files
    (``specs/<name>.json`` → ``{ template, parameters }``) into ephemeral service
    folders so the rest of the pipeline treats them exactly like hand-authored
    folders. The folders are removed — and any backend-assigned ``service_id``
    synced to the committed ``<name>.service.json`` sidecar — when the command
    finishes. ``format`` and ``populate`` are skipped: they operate on the
    committed files themselves, not the expanded view.
    """
    sub = ctx.invoked_subcommand
    if sub and sub != "format":
        from .preset_cache import refreshing_presets

        ctx.with_resource(refreshing_presets())
    # ``format``/``populate``/``propose-schema`` read the committed files; ``expand``
    # writes the informal expanded/ tree from the param file directly — none of
    # them want the ephemeral whole-repo render.
    if not sub or sub in {"format", "populate", "expand", "unpack", "download", "propose-schema"}:
        return
    try:
        ctx.with_resource(materialized_param_specs(Path.cwd(), for_upload=sub == "upload"))
    except ParamRenderError as exc:
        console.print(f"[red]✗[/red] Param render error: {exc}")
        raise typer.Exit(1) from exc


# ---------------------------------------------------------------------------
# show — locate the three files belonging to a service and print their
# fully-expanded payload (provider + offering + listing). ``service_name``
# matches the first column of ``data list`` output; see ``_list_services_impl``
# below for the resolution algorithm it mirrors. Data is loaded through the
# seller's ``load_data_file`` wrapper so $preset sentinels are replaced with
# their expanded records before display — the CLI shows the same shape the
# upload / validate pipeline sees.
# ---------------------------------------------------------------------------


def _resolve_service_paths(data_dir: Path, service_name: str) -> tuple[Path | None, Path | None, Path | None]:
    """Return ``(provider_file, offering_file, listing_file)`` for *service_name*.

    Mirrors ``_list_services_impl``'s resolution order:
    listing.name → offering.name → provider at <listing_dir>/../../.
    Any slot may be ``None`` if the corresponding file is missing.
    """
    for listing_file, _fmt, listing_data in find_files_by_pattern(data_dir, "listing_v1"):
        offering_file: Path | None = None
        offering_name = ""
        offering_results = find_files_by_pattern(listing_file.parent, "offering_v1")
        if offering_results:
            offering_file, _, offering_data = offering_results[0]
            offering_name = offering_data.get("name", "")

        resolved = listing_data.get("name") or offering_name
        if resolved != service_name:
            continue

        # In the flat specs/ layout the provider lives beside the listing.
        provider_file: Path | None = None
        provider_results = find_files_by_pattern(listing_file.parent, "provider_v1")
        if provider_results:
            provider_file = provider_results[0][0]

        return provider_file, offering_file, listing_file
    return None, None, None


def _render_output(payload: Any, output_format: str) -> None:
    """Emit *payload* on stdout. ``json`` gets rich syntax highlighting;
    ``text`` prints plain JSON without colour (better for piping).
    """
    text = json.dumps(payload, indent=2, default=str, ensure_ascii=False)
    if output_format == "json":
        console.print(Syntax(text, "json", theme="monokai", line_numbers=False))
    elif output_format == "text":
        print(text)
    else:
        console.print(f"[red]Unknown format: {output_format!r}. Use 'json' or 'text'.[/red]")
        raise typer.Exit(code=1)


@app.command("show")
def show_service(
    service_name: str = typer.Argument(
        ...,
        help="Service name (first column of 'usvc seller specs list services' output).",
    ),
    only_provider: bool = typer.Option(False, "--provider", help="Show only provider data."),
    only_offering: bool = typer.Option(False, "--offering", help="Show only offering data."),
    only_listing: bool = typer.Option(False, "--listing", help="Show only listing data."),
    data_dir: Path | None = typer.Option(
        None,
        "--data-dir",
        "-d",
        help="Directory containing data files (default: current directory).",
    ),
    output_format: str = typer.Option(
        "json",
        "--format",
        "-f",
        help="Output format: json (syntax-highlighted) or text (plain).",
    ),
) -> None:
    """Show expanded data for a service.

    By default prints provider + offering + listing as a single JSON
    object keyed by section. Pass one or more of ``--provider``,
    ``--offering``, ``--listing`` to restrict the output — with exactly
    one flag set, the selected section is emitted unwrapped for easy
    piping into ``jq``.

    Data is loaded through the seller's preset-aware loader, so any
    ``$doc_preset`` / ``$file_preset`` sentinels have already been
    replaced with the expanded records from ``unitysvc-data``.
    """
    if data_dir is None:
        data_dir = Path.cwd()
    if not data_dir.is_absolute():
        data_dir = Path.cwd() / data_dir
    if not data_dir.exists():
        console.print(f"[red]Data directory not found: {data_dir}[/red]")
        raise typer.Exit(code=1)

    provider_file, offering_file, listing_file = _resolve_service_paths(data_dir, service_name)
    platform_folder = _find_pooled_service(data_dir, service_name) if listing_file is None else None
    if platform_folder is not None:
        # A pooled service (#2569): its own files plus the member template
        # it is published with.
        sections_ps = _load_pooled_service_files(platform_folder)
        sections_ps["member_template"] = load_member_template(platform_folder)
        chosen = [
            k for k, on in (("provider", only_provider), ("offering", only_offering), ("listing", only_listing)) if on
        ]
        if len(chosen) == 1:
            _render_output(sections_ps[chosen[0]], output_format)
        elif chosen:
            _render_output({k: sections_ps[k] for k in chosen}, output_format)
        else:
            _render_output(sections_ps, output_format)
        return
    if listing_file is None:
        console.print(
            f"[red]Service not found: {service_name!r}. "
            f"Run 'usvc seller specs list services' to see available service names.[/red]"
        )
        raise typer.Exit(code=1)

    def _load(path: Path | None) -> dict[str, Any]:
        if path is None:
            return {}
        data, _ = load_data_file(path)
        return data

    provider_data = _load(provider_file)
    offering_data = _load(offering_file)
    listing_data = _load(listing_file)

    flags = {
        "provider": only_provider,
        "offering": only_offering,
        "listing": only_listing,
    }
    selected = [name for name, on in flags.items() if on]
    sections = {
        "provider": provider_data,
        "offering": offering_data,
        "listing": listing_data,
    }

    if not selected:
        _render_output(sections, output_format)
    elif len(selected) == 1:
        # Unwrapped for single-section — more jq-friendly.
        _render_output(sections[selected[0]], output_format)
    else:
        _render_output({k: sections[k] for k in selected}, output_format)


@app.command("expand")
def expand_service(
    name: str = typer.Argument(
        ...,
        help="Service name: a param file (specs/<NAME>.json) or a service folder (specs/<NAME>/).",
    ),
    output_dir: Path | None = typer.Option(
        None,
        "--output-dir",
        "-o",
        help=(
            "Directory to expand into (default: <repo>/expanded — the one tree discovery ignores). "
            "The full <service_name> path is created beneath it, so several services never collide."
        ),
    ),
    flat: bool = typer.Option(
        False,
        "--flat",
        help=(
            "Write the spec files directly into the directory, without the <service_name>/ subfolder "
            "(predictable paths). Holds one service at a time; best paired with --output-dir."
        ),
    ),
    inplace: bool = typer.Option(
        False,
        "--inplace",
        help=(
            "Replace the param file specs/<NAME>.json with the service folder specs/<NAME>/, to be "
            "edited by hand from then on. Not with --output-dir or --flat."
        ),
    ),
    force: bool = typer.Option(
        False,
        "--force",
        help=(
            "Overwrite what is in the way: files that differ and, with --inplace, other layouts of the "
            "service under specs/. Never writes through a symlink."
        ),
    ),
    data_dir: Path | None = typer.Option(
        None,
        "--data-dir",
        "-d",
        help="Repo root or specs/ directory (default: current directory).",
    ),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Expand a service for inspection, or in place with ``--inplace``.

    Accepts either a local-template param file, a remote system-template param
    file (including ``member-services/`` members), or a hand-authored service
    folder. System templates are preview-rendered by the seller API; this never
    creates a service or task.
    and writes ``expanded/<NAME>/`` (provider + offering + listing + bundled
    files) at the repo root, **fully resolved**: docs referenced by a relative
    path (e.g. a shared ``../../docs/*.j2``) are inlined, ``$doc_preset`` /
    ``$file_preset`` references are resolved (best-effort — a broken preset warns
    and is left as-authored rather than failing), and every ``.j2`` is rendered in
    local/gateway test modes. The folder is yours to read, diff, or delete — it is
    **never** validated or uploaded, and discovery ignores it, so it may go stale
    until you re-run ``expand --force``. Use ``--output-dir`` to expand elsewhere, or
    ``--flat`` to drop the ``<NAME>/`` subfolder.

    With ``--inplace`` the param file of a local or system template becomes the
    hand-written folder ``specs/<NAME>/``: provider, offering, listing and the
    files they name, with ``<NAME>.service.json`` moved to its ``service.json``
    and ``<NAME>.override.json`` merged in. The param file is removed. Nothing
    changes when the service does not render or validate.
    Document presets stay as ``$doc_preset`` / ``$file_preset`` references.

    Nothing existing is overwritten without ``--force``: the command lists what
    it would replace and stops. A file that already holds what would be written
    (ignoring ``time_created``) is left as it is, as are files it does not write.
    """
    if inplace and (output_dir is not None or flat):
        console.print("[red]✗[/red] --inplace cannot be combined with --output-dir or --flat.")
        raise typer.Exit(1)
    start = (data_dir or Path.cwd()).resolve()
    specs_root = specs_layout.resolve_specs_root(start)
    param_file = specs_root / f"{name}.json"
    repo_root = specs_root.parent.parent if specs_root.parent.name == "services" else specs_root.parent
    platform_name = name
    for dirname in MEMBER_SERVICES_DIRNAMES:
        platform_name = platform_name.removeprefix(f"{dirname}/")
    for dirname in MEMBER_SERVICES_DIRNAMES:
        platform_param_file = repo_root / dirname / f"{platform_name}.json"
        if not param_file.is_file() and platform_param_file.is_file():
            param_file = platform_param_file
            break
    service_dir = specs_root / name
    is_folder_service = service_dir.is_dir() and any(
        (service_dir / f"listing{suffix}").is_file() for suffix in (".json", ".toml")
    )
    if ".." in Path(name).parts or Path(name).is_absolute():
        console.print(f"[red]✗[/red] Not a service name: {name}")
        raise typer.Exit(1)
    try:
        if inplace:
            if not (param_file.is_file() and is_param_file(param_file)):
                console.print(f"[red]✗[/red] --inplace needs a param file; there is none for {name} under {specs_root}")
                raise typer.Exit(1)
            _expand_inplace_command(param_file, api_key=api_key, base_url=base_url, force=force)
            return
        if param_file.is_file() and is_param_file(param_file):
            data = load_param_data(param_file)
            if _resolve_template_dir_or_none(param_file, data.get("template")) is None:
                if not api_key:
                    console.print(
                        "[red]✗[/red] System-template expansion requires --api-key or UNITYSVC_SELLER_API_KEY."
                    )
                    raise typer.Exit(1)
                with Client(api_key=api_key, base_url=base_url) as client:
                    folder = _expand_system_param_file(
                        client, param_file, output_dir=output_dir, flat=flat, force=force
                    )
            else:
                folder = expand_param_file(param_file, output_dir=output_dir, flat=flat, force=force)
        elif is_folder_service:
            folder = expand_service_folder(service_dir, output_dir=output_dir, flat=flat, force=force)
        elif param_file.is_file():
            console.print(
                f"[red]✗[/red] {param_file.name} is not a param file (a {{template?, parameters}} spec), "
                f"and {name}/ is not a service folder."
            )
            raise typer.Exit(1)
        else:
            console.print(f"[red]✗[/red] No param file {name}.json or service folder {name}/ found under {specs_root}")
            raise typer.Exit(1)
    except ParamRenderError as exc:
        console.print(f"[red]✗[/red] Param render error: {exc}")
        raise typer.Exit(1) from exc
    except ExpandError as exc:
        console.print(f"✗ {exc}", style="red", markup=False, soft_wrap=True)
        raise typer.Exit(1) from exc
    console.print(f"[green]✓[/green] Expanded to {folder}")
    if output_dir is None:
        console.print("[dim]Inspection only — not part of the catalog; re-run 'expand' to refresh.[/dim]")
    else:
        # Only the default expanded/ tree is auto-excluded from discovery.
        console.print(
            "[dim]Inspection only. Note: a custom --output-dir is not auto-ignored by discovery — "
            "keep it outside the catalog (or gitignored) so it isn't picked up as a service.[/dim]"
        )


def _expand_inplace_command(param_file: Path, *, api_key: str | None, base_url: str, force: bool) -> None:
    def preview(path: Path) -> dict[str, dict[str, Any]]:
        if not api_key:
            console.print("[red]✗[/red] System-template expansion requires --api-key or UNITYSVC_SELLER_API_KEY.")
            raise typer.Exit(1)
        with Client(api_key=api_key, base_url=base_url) as client:
            return _preview_system_param_file(client, path)

    result = expand_in_place(param_file, preview=preview, force=force)
    console.print(f"✓ {param_file.name} is now {result.folder}", style="green", markup=False)
    if result.renamed_to:
        console.print(f"The folder is named after the service: {result.renamed_to}", markup=False)
    for warning in result.warnings:
        console.print(f"Warning: {warning}", style="yellow", markup=False)


# Register subcommands
app.command("validate")(specs_layout.validate)
app.command("format")(format_data.format_data)
app.command("populate")(populate.populate)
app.command("upload")(upload_cmd.upload)
app.command("pack")(package_commands.pack)
app.command("unpack")(package_commands.unpack)
app.command("download")(package_commands.download)
app.command("propose-schema")(schema_proposal.propose_schema_command)

# Test commands - hyphenated for clarity (verb-noun)
app.command("list-tests")(example.list_code_examples)
app.command("run-tests")(example.run_local)
app.command("show-test")(example.show_test)

# Create combined list subgroup
list_app = typer.Typer(help="List local data files")


def _load_pooled_service_files(folder: Path) -> dict[str, dict[str, Any]]:
    """The provider/offering/listing of a pooled service folder (loaded as-is)."""
    out: dict[str, dict[str, Any]] = {}
    for kind in ("provider", "offering", "listing"):
        path = next(
            (folder / f"{kind}{suffix}" for suffix in (".json", ".toml") if (folder / f"{kind}{suffix}").is_file()),
            None,
        )
        out[kind] = load_data_file(path)[0] if path is not None else {}
    return out


def _find_pooled_service(data_dir: Path, service_name: str) -> Path | None:
    """The pooled service folder whose listing name (or ``<provider>/<name>``) matches."""
    for folder in find_pooled_service_folders(data_dir):
        listing = _load_pooled_service_files(folder)["listing"]
        if service_name in (listing.get("name"), f"{folder.parent.name}/{folder.name}", folder.name):
            return folder
    return None


def _list_services_impl(data_dir: Path | None):
    """Implementation of services listing."""
    # Set data directory
    if data_dir is None:
        data_dir = Path.cwd()

    if not data_dir.is_absolute():
        data_dir = Path.cwd() / data_dir

    if not data_dir.exists():
        console.print(f"[red]Data directory not found: {data_dir}[/red]")
        raise typer.Exit(code=1)

    console.print(f"[blue]Scanning for services in:[/blue] {data_dir}\n")

    # Find all listing files (ordinary discovery skips pooled-services/)
    listing_results = find_files_by_pattern(data_dir, "listing_v1")
    platform_folders = find_pooled_service_folders(data_dir)

    if not listing_results and not platform_folders:
        console.print("[yellow]No services found.[/yellow]")
        raise typer.Exit(code=0)

    # Build service information
    services = []

    for listing_file, _format, listing_data in listing_results:
        # Get listing name and status
        listing_name = listing_data.get("name", "")
        listing_status = listing_data.get("status", "")

        # Find corresponding offering file (same directory)
        offering_results = find_files_by_pattern(listing_file.parent, "offering_v1")
        offering_name = ""
        offering_status = ""
        offering_data: dict[str, Any] = {}
        if offering_results:
            _, _fmt, offering_data = offering_results[0]
            offering_name = offering_data.get("name", "")
            offering_status = offering_data.get("status", "")

        # Service name: listing name, or offering name if listing name not specified
        service_name = listing_name or offering_name or "unknown"

        # Provider lives beside the listing in the flat specs/ layout.
        provider_name = ""
        provider_status = ""
        provider_results = find_files_by_pattern(listing_file.parent, "provider_v1")
        if provider_results:
            _, _fmt, provider_data = provider_results[0]
            provider_name = provider_data.get("name", "")
            provider_status = provider_data.get("status", "")

        # Compute service status: draft > deprecated > ready
        statuses = [s for s in [provider_status, offering_status, listing_status] if s]
        if "draft" in statuses:
            service_status = "draft"
        elif "deprecated" in statuses:
            service_status = "deprecated"
        elif statuses and all(s == "ready" for s in statuses):
            service_status = "ready"
        else:
            service_status = statuses[0] if statuses else ""

        # Get service_id from the folder's service.json if it exists
        service_id = read_service_id(listing_file.parent) or ""

        # Get relative paths
        try:
            listing_rel = listing_file.relative_to(data_dir)
        except ValueError:
            listing_rel = listing_file

        services.append(
            {
                "service_name": service_name,
                "kind": "service",
                "provider_name": provider_name,
                "status": service_status,
                "listing_file": str(listing_rel),
                "service_id": service_id,
            }
        )

    # Pooled services (#2569): published with their member template.
    for folder in platform_folders:
        data = _load_pooled_service_files(folder)
        statuses = [d.get("status", "") for d in data.values() if d.get("status")]
        try:
            listing_rel = (folder / "listing.json").relative_to(data_dir)
        except ValueError:
            listing_rel = folder / "listing.json"
        services.append(
            {
                "service_name": data["listing"].get("name") or f"{folder.parent.name}/{folder.name}",
                "kind": "pooled",
                "provider_name": data["provider"].get("name", ""),
                "status": "draft"
                if "draft" in statuses
                else ("deprecated" if "deprecated" in statuses else (statuses[0] if statuses else "")),
                "listing_file": str(listing_rel),
                "service_id": read_pooled_service_id(folder) or "",
            }
        )

    # Display results in table
    table = Table(title="Services")
    table.add_column("Name", style="cyan")
    table.add_column("Kind", style="green")
    table.add_column("Provider", style="blue")
    table.add_column("Status", style="magenta")
    table.add_column("Service ID", style="yellow")
    table.add_column("File", style="dim")

    for svc in services:
        service_id = svc["service_id"][:8] + "..." if svc["service_id"] else "-"
        table.add_row(
            svc["service_name"],
            svc["kind"],
            svc["provider_name"] or "-",
            svc["status"] or "-",
            service_id,
            svc["listing_file"],
        )

    console.print(table)
    console.print(f"\n[green]Total:[/green] {len(services)} service(s)")


@list_app.callback(invoke_without_command=True)
def list_callback(
    ctx: typer.Context,
    data_dir: Path = typer.Option(
        None,
        "--data-dir",
        "-d",
        help="Directory containing data files (default: current directory)",
    ),
):
    """List local data files. Without a subcommand, lists all services."""
    if ctx.invoked_subcommand is None:
        _list_services_impl(data_dir)


@list_app.command("services")
def list_services_cmd(
    data_dir: Path | None = typer.Argument(
        None,
        help="Directory containing data files (default: current directory)",
    ),
):
    """List all services with their provider, offering, and listing files."""
    _list_services_impl(data_dir)


# Add existing list commands from list.py
list_app.command("providers")(list_cmd.list_providers)
list_app.command("sellers")(list_cmd.list_sellers)
list_app.command("offerings")(list_cmd.list_offerings)
list_app.command("listings")(list_cmd.list_listings)

app.add_typer(list_app, name="list")
