"""Spec ZIPs on the command line (unitysvc#3372): ``usvc seller specs pack | unpack`` work on local
files, ``usvc seller services download-specs`` fetches a service's from the platform."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any
from uuid import UUID

import typer
from rich.console import Console
from rich.markup import escape

from .client import Client
from .commands._helpers import api_key_option, base_url_option
from .exceptions import APIError, SellerSDKError
from .expand_output import ExpandError, Plan, apply, plan_writes, refuse_symlinks
from .params_render import discover_system_param_files, invocation_cwd, service_name_for_param
from .pooled_services import find_pooled_service_folders, pooled_service_sidecar
from .spec_package import (
    SPEC_ZIP_SUFFIX,
    SpecPackageError,
    is_catalog_zip,
    is_pooled_bundle,
    pack_service,
    read_spec_zip,
    sidecar_for_zip,
    specs_root,
    write_spec_zip,
)
from .upload import _pooled_service_name, catalog_layout_conflicts, catalog_layouts
from .utils import (
    EXPANDED_DIRNAME,
    PACKED_DIRNAME,
    POOLED_SERVICES_DIRNAME,
    find_files_by_pattern,
    is_hidden_path,
    is_production,
    service_name_matches,
    write_sidecar,
)

console = Console()


def _fail(message: str) -> typer.Exit:
    console.print(f"[red]✗[/red] {escape(message)}")
    return typer.Exit(1)


def _default_output_dir() -> Path:
    """``packed/`` beside ``specs/``: discovery never looks there."""
    here = invocation_cwd()
    for folder in (here, *here.parents):
        if folder.name == "specs":
            return folder.parent / PACKED_DIRNAME
    root = specs_root(here)
    return (root.parent if root != here else here) / PACKED_DIRNAME


def pack(
    name: str | None = typer.Argument(
        None, help="Service name (fnmatch pattern, e.g. 'acme/*'). Omit to pack every service folder."
    ),
    output_dir: Path | None = typer.Option(
        None, "--output-dir", "-o", help="Where to write <name>.spec.zip (default: <repo>/packed).", show_default=False
    ),
) -> None:
    """Write each service's spec ZIP: its entry files and the files they depend on.

    Shared files from outside the service's folder are copied into the ZIP, and
    the references to them are rewritten in the copy only. Credentials, unrelated
    files and generators are left out, and so is service.json: the folder is not
    changed. A service rendered from a local template is packed as rendered.
    """
    data_dir = Path.cwd()
    conflicts = catalog_layout_conflicts(data_dir)
    if conflicts:
        raise _fail("; ".join(conflicts))

    services: dict[Path, tuple[str, bool]] = {}
    for listing_file, _, data in find_files_by_pattern(data_dir, "listing_v1"):
        folder = listing_file.parent
        services[folder] = (str(data.get("name") or folder.name), False)
    for folder in find_pooled_service_folders(data_dir):
        services[folder] = (_pooled_service_name(folder), True)
    pattern = name or "*"
    selected = {folder: info for folder, info in services.items() if service_name_matches(info[0], pattern)}
    if not selected:
        system = [
            p for p in discover_system_param_files(data_dir) if service_name_matches(service_name_for_param(p), pattern)
        ]
        if system:
            raise _fail("A system template is rendered by the platform; its service has no files to pack.")
        raise _fail(f"No service folder matches {name!r}." if name else "No service folders found.")

    target = invocation_cwd() / output_dir if output_dir is not None else _default_output_dir()
    failed = 0
    for folder, (service_name, pooled) in sorted(selected.items()):
        try:
            if any(part in ("", ".", "..") for part in service_name.split("/")):
                raise SpecPackageError(f"invalid service name {service_name!r}")
            content = write_spec_zip(pack_service(folder, catalog_dir=data_dir, pooled=pooled))
        except (ValueError, OSError) as exc:
            failed += 1
            console.print(f"[red]✗[/red] {escape(service_name)}: {escape(str(exc))}")
            continue
        output = target / f"{service_name}{SPEC_ZIP_SUFFIX}"
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(content)
        console.print(f"[green]✓[/green] {escape(service_name)} → {escape(str(output))}")
    if failed:
        raise typer.Exit(1)


def unpack(
    archive: Path = typer.Argument(..., help="The <name>.spec.zip to unpack."),
    output_dir: Path | None = typer.Option(
        None, "--output-dir", "-o", help="The service folder to write (default: <name>/ beside the ZIP)."
    ),
) -> None:
    """Unpack a spec ZIP into a service folder, byte for byte.

    The ZIP's <name>.service.json, when there is one, is copied to the folder's
    service.json. The ZIP is kept: delete it (or unpack elsewhere) before
    uploading, as a service has one layout.
    """
    if not archive.is_file():
        raise _fail(f"No such file: {archive}")
    target = output_dir or archive.with_name(archive.name.removesuffix(SPEC_ZIP_SUFFIX).removesuffix(".zip"))
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        raise _fail(f"{target} exists and is not an empty folder.")
    try:
        files = read_spec_zip(archive.read_bytes())
    except SpecPackageError as exc:
        raise _fail(str(exc)) from exc
    for path, content in files.items():
        destination = target / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
    sidecar = sidecar_for_zip(archive)
    if sidecar.is_file() and "service.json" not in files:
        (target / "service.json").write_bytes(sidecar.read_bytes())
    console.print(f"[green]✓[/green] Unpacked {len(files)} file(s) to {escape(str(target))}")


def _find_service(client: Client, reference: str) -> tuple[str, str]:
    """``(service id, name)`` of a service given by id, id prefix or exact name."""
    try:
        UUID(reference)
    except ValueError:
        page = client.services.list(name=reference, limit=200)
        rows = list(getattr(page, "data", page))
        # A revision shares its service's name; the files to edit are the service's own.
        rows = [row for row in rows if not isinstance(getattr(row, "revision_of", None), UUID)] or rows
        if len(rows) == 1:
            return str(rows[0].id), str(rows[0].name)
        if rows:
            listed = ", ".join(str(row.id) for row in rows)
            raise _fail(f"{reference!r} matches several services; give one id: {listed}")
    record = client.services.get(reference)
    service_id = getattr(record, "service_id", None) or getattr(record, "id", None)
    return str(service_id), str(getattr(record, "name", None) or getattr(record, "service_name", None))


def _write_with_identity(
    folder: Path, root: Path, files: dict[str, bytes], identity: Path, service_id: str, *, force: bool, production: bool
) -> None:
    """Write ``files`` and the identity sidecar ``identity`` into ``folder``, all or none.

    ``files`` are a service's spec files, or the one ZIP of them.

    Nothing is written through a link below ``root``, and nothing already there is replaced without
    ``force``. As everywhere, only production changes the id a sidecar already names.
    """
    record: dict[str, Any] = {}
    readable = True
    existing = folder / identity
    if existing.exists():
        try:
            loaded = json.loads(existing.read_text(encoding="utf-8"))
            readable = isinstance(loaded, dict)
            record = loaded if readable else {}
        except ValueError:
            readable = False
    known = record.get("service_id")
    with tempfile.TemporaryDirectory() as staging:
        built = Path(staging)
        for path, content in files.items():
            (built / path).parent.mkdir(parents=True, exist_ok=True)
            (built / path).write_bytes(content)
        if not readable or not known or (production and known != service_id):
            write_sidecar(built / identity, {**record, "service_id": service_id})
        plan = plan_writes(built, folder, root)
        # Adding an id to a sidecar that has none loses nothing.
        adds_id = existing if readable and not known else None
        Plan(conflicts=[path for path in plan.conflicts if path != adds_id]).check(force=force)
        apply(plan, folder)


def _refuse_second_layout(name: str, target: Path, *, unpacking: bool) -> None:
    """Fail when writing ``target`` would have the service ``name`` written in two ways.

    What lies beside ``target`` counts wherever it is; the rest of the catalog under the current
    directory counts only when ``upload`` would find ``target`` there.
    """
    leaf = target.name if unpacking else target.name.removesuffix(SPEC_ZIP_SUFFIX).removesuffix(".zip")
    folder, param, archive = (target.with_name(leaf + end) for end in ("", ".json", SPEC_ZIP_SUFFIX))
    held = [param, archive] if unpacking else [param]
    if not unpacking and any((folder / f"listing{end}").is_file() for end in (".json", ".toml")):
        raise _fail(f"{folder}/ already holds this service; pass --unpack to update it, or --output.")
    for other in held:
        if other.is_file():
            raise _fail(f"{other} already holds this service; delete it, or pass --output.")

    here = Path.cwd()
    if unpacking:
        if not target.is_relative_to(here) or is_hidden_path(target, here):
            return
        if target.relative_to(here).parts[:1] in ((PACKED_DIRNAME,), (EXPANDED_DIRNAME,)):
            return
    elif not is_catalog_zip(target, specs_root(here)):
        return
    try:
        layouts = catalog_layouts(here)
    except (ValueError, OSError) as exc:
        raise _fail(f"Cannot check the catalog under {here}: {exc}") from exc
    for other_name, kind, path in layouts:
        if other_name == name and path != target:
            raise _fail(f"The {kind} {path} already holds this service; pass --output to write elsewhere.")


def download(
    service: str = typer.Argument(..., help="Service id (or prefix) or exact service name."),
    output: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help="The ZIP to write, or with --unpack the folder (default: <name>.spec.zip, or <name>/, "
        "under the current directory).",
        show_default=False,
    ),
    unpack_files: bool = typer.Option(
        False, "--unpack", help="Write the service folder and its service.json instead of a ZIP."
    ),
    force: bool = typer.Option(False, "--force", help="Overwrite files that differ."),
    api_key: str | None = api_key_option(),
    base_url: str = base_url_option(),
) -> None:
    """Download the spec ZIP a service was uploaded as, with its <name>.service.json.

    Only services uploaded as spec ZIPs have one: not those uploaded as direct
    JSON, nor those managed by a template.
    """
    if not api_key:
        raise _fail("Missing seller API key. Set $UNITYSVC_SELLER_API_KEY or pass --api-key.")
    try:
        with Client(api_key=api_key, base_url=base_url) as client:
            service_id, name = _find_service(client, service)
            content = client.services.download(service_id)
        files = read_spec_zip(content)
    except (APIError, SellerSDKError, SpecPackageError) as exc:
        raise _fail(str(exc)) from exc

    pooled = unpack_files and is_pooled_bundle(files)
    named = output is not None
    if output is None:
        if any(part in ("", ".", "..") for part in name.split("/")) or os.path.isabs(name):
            raise _fail(f"The service name {name!r} is not a path; pass --output.")
        output = Path(name) if unpack_files else Path(f"{name}{SPEC_ZIP_SUFFIX}")
        if pooled:
            output = POOLED_SERVICES_DIRNAME / output
    target = Path(os.path.abspath(output))
    try:
        # A link below the current directory is not followed on the way to the output, named or not.
        # An --output folder may itself be one, and so may anything above a path outside.
        if named and target.is_relative_to(Path.cwd()):
            refuse_symlinks(Path.cwd(), target)
    except ExpandError as exc:
        raise _fail(str(exc)) from exc
    if unpack_files and pooled and target.parent.parent.name != POOLED_SERVICES_DIRNAME:
        raise _fail(
            f"A pooled service is uploaded only from {POOLED_SERVICES_DIRNAME}/<provider>/<name>/; "
            f"{output} is not such a folder."
        )
    _refuse_second_layout(name, target, unpacking=unpack_files)
    if unpack_files:
        identity = pooled_service_sidecar(target).name if pooled else "service.json"
        try:
            # A folder named with --output may itself be a link; one this command chose may not be.
            _write_with_identity(
                target,
                target if named else Path.cwd(),
                files,
                Path(identity),
                service_id,
                force=force,
                production=is_production(base_url),
            )
        except (ExpandError, OSError) as exc:
            raise _fail(str(exc)) from exc
        console.print(f"[green]✓[/green] Downloaded {escape(name)} to {escape(str(output))}/")
        return
    try:
        _write_with_identity(
            target.parent,
            target.parent if named else Path.cwd(),
            {target.name: content},
            Path(sidecar_for_zip(target).name),
            service_id,
            force=force,
            production=is_production(base_url),
        )
    except (ExpandError, OSError) as exc:
        raise _fail(str(exc)) from exc
    console.print(f"[green]✓[/green] Downloaded {escape(name)} to {escape(str(output))}")
