"""Flat ``specs/`` layout helpers + the ``validate`` command.

The ``specs`` command group itself lives in ``specs.py``, which registers the
``validate`` defined here. This module holds the layout rules and the folder
discovery/validation helpers (callback-free, so it can be unit-tested in
isolation).

The flat layout (unitysvc#1263) replaces the nested
``data/<provider>/services/<svc>/`` tree with one self-contained folder per
Service, named by the (namespaced) service name::

    specs/<provider>/<name...>/
        provider.json      # the provider that owns this service
        offering.json      # (or offering.toml) — the offering
        listing.json       # (or listing.toml)  — the single listing
        service.json       # optional: service_id + upload provenance

Key differences from the legacy ``data/`` layout, all enforced here:

- **No ``schema`` field.** The *filename* is the type discriminator, so spec
  files must not carry a ``schema`` key.
- **No directory traversal for information.** Every folder is self-contained;
  the provider lives beside the offering and listing rather than two levels up.
- **The folder path is the service name.** ``listing.name`` must equal the
  folder's path relative to ``specs/`` (e.g. ``parasail/deepseek-ai/DeepSeek``).
- **Three required files** per folder: ``provider``, ``offering``, ``listing``
  (``.json`` or ``.toml``). ``service.json`` is optional provenance written by
  ``upload``.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import typer
import unitysvc_core
from rich.console import Console
from rich.markup import escape
from unitysvc_core.parameter_usage import validate_required_parameter_usage
from unitysvc_core.validator import DataValidator

from .instance_spec_source import check_remote_instance_spec
from .params_render import check_local_templates, discover_system_param_files, validate_system_param_file
from .pooled_services import (
    find_pooled_service_folders,
    read_pooled_service_id,
    validate_pooled_service_folder,
)
from .price_headline import check_channel_price_headline
from .spec_package import (
    discover_spec_zips,
    is_pooled_bundle,
    prepare_bundle,
    read_spec_zip,
    sidecar_for_zip,
    zip_service_name,
)
from .storage import ContentHasher
from .upload import _build_service_payload, catalog_layout_conflicts
from .utils import POOLED_SERVICES_DIRNAME, inside_service, is_hidden_path

app = typer.Typer(help="Local operations on the flat specs/ layout")
console = Console()

# Spec files that must exist in every service folder (service.json is optional).
REQUIRED_KINDS: tuple[str, ...] = ("provider", "offering", "listing")

_DATA_SUFFIXES = (".json", ".toml")


def resolve_specs_root(start: Path) -> Path:
    """Resolve the ``specs/`` root from a user-supplied path.

    Accepts, in order:

    - a top-level ``specs/`` subdir (classic layout, or when *start* is the
      ``services/`` wrapper itself),
    - a ``services/specs/`` subdir (the post-migration layout, so
      ``usvc_seller`` run from the **repo root** finds the catalog without a
      ``cd services/``),
    - otherwise *start* itself (the ``specs/`` dir, or a subtree of it).

    Service names are computed relative to this root, so returning the true
    ``specs/`` dir — not the repo root above it — is what keeps
    ``<provider>/<service>`` names matching their folder paths.
    """
    for candidate in (start / "specs", start / "services" / "specs"):
        if candidate.is_dir():
            return candidate
    return start


def _find_kind_file(folder: Path, kind: str) -> tuple[Path | None, list[Path]]:
    """Return ``(the single <kind>.{json,toml}, all_matches)`` in *folder*."""
    matches = [folder / f"{kind}{suffix}" for suffix in _DATA_SUFFIXES]
    present = [p for p in matches if p.is_file()]
    return (present[0] if len(present) == 1 else None), present


def find_service_folders(root: Path) -> list[Path]:
    """Every folder under *root* that contains a ``listing.{json,toml}``."""
    folders: set[Path] = set()
    for suffix in _DATA_SUFFIXES:
        for listing in root.rglob(f"listing{suffix}"):
            if is_hidden_path(listing, root):
                continue
            # Pooled services publish through their own endpoint (#2569).
            if POOLED_SERVICES_DIRNAME in listing.relative_to(root).parts:
                continue
            if not inside_service(listing.parent, root):
                folders.add(listing.parent)
    return sorted(folders)


def validate_service_folder(validator: DataValidator, root: Path, folder: Path) -> list[str]:
    """Validate a single ``specs/`` service folder; return error strings."""
    errors: list[str] = []
    rel_folder = folder.relative_to(root).as_posix()

    # Stale override files were folded into service.json by the migration.
    for override in sorted(folder.glob("*.override.*")):
        errors.append(
            f"{override.relative_to(root)}: legacy override file — fold it into "
            f"service.json (the flat layout stores service_id there)"
        )

    # Required spec files present, exactly one format each.
    kind_files: dict[str, Path] = {}
    for kind in REQUIRED_KINDS:
        single, present = _find_kind_file(folder, kind)
        if not present:
            errors.append(f"{rel_folder}: missing required {kind} file ({kind}.json or {kind}.toml)")
        elif len(present) > 1:
            names = ", ".join(p.name for p in present)
            errors.append(f"{rel_folder}: multiple {kind} files ({names}) — keep exactly one")
        else:
            kind_files[kind] = single  # type: ignore[assignment]

    # Load each spec file once. Core validates the three together, each one
    # the others' context (the listing's routing_vars, the offering's channel
    # parameters, the provider's name), without reading them again.
    loaded: dict[str, dict[str, Any]] = {}
    for kind, path in kind_files.items():
        data, load_errors = validator.load_data_file(path)
        if load_errors or not isinstance(data, dict):
            errors.extend(f"{path.relative_to(root)}: {e}" for e in (load_errors or ["failed to load"]))
            continue
        if "schema" in data:
            errors.append(
                f"{path.relative_to(root)}: remove the 'schema' field — the filename is the "
                f"discriminator in the specs/ layout"
            )
        loaded[kind] = data
    try:
        results = validator.validate_service(
            provider=loaded.get("provider"),
            offering=loaded.get("offering"),
            listing=loaded.get("listing"),
            service_dir=folder,
        )
    except Exception as exc:  # noqa: BLE001 — surface, don't crash the run
        results = {kind: [f"validation raised {type(exc).__name__}: {exc}"] for kind in loaded}
    for kind, file_errors in results.items():
        errors.extend(f"{kind_files[kind].relative_to(root)}: {e}" for e in file_errors)
    for warning in validator.service_warnings(loaded.get("offering"), folder):
        label = "WARNING" if warning.loud else "Warning"
        console.print(f"{rel_folder}: {label}: {warning}", style="yellow", markup=False)
    # Core fetches nothing: a URL instance spec is downloaded here and checked the same way.
    remote_errors, remote_warnings = check_remote_instance_spec(loaded.get("offering"))
    for warning_text in remote_warnings:
        console.print(f"{rel_folder}: Warning: {warning_text}", style="yellow", markup=False)
    errors.extend(f"offering: {e}" for e in remote_errors)

    # The folder path under specs/ must equal the listing (service) name.
    listing = loaded.get("listing")
    if listing is not None:
        # A channel-keyed price's headline is the only string the catalog
        # row renders, so it has to describe every channel — see
        # price_headline for the failure this caught in production.
        errors.extend(
            f"{kind_files['listing'].relative_to(root)}: {e}"
            for e in check_channel_price_headline(listing.get("list_price"))
        )
        listing_name = listing.get("name")
        if listing_name != rel_folder:
            errors.append(
                f"{rel_folder}: listing name {listing_name!r} does not match the folder path "
                f"{rel_folder!r} — the folder under specs/ must be the service name"
            )

    # Optional service.json: if present, must be a JSON object.
    service_file = folder / "service.json"
    if service_file.is_file():
        data, load_errors = validator.load_data_file(service_file)
        if load_errors or not isinstance(data, dict):
            errors.append(f"{service_file.relative_to(root)}: not a valid JSON object")
        elif "schema" in data:
            errors.append(f"{service_file.relative_to(root)}: remove the 'schema' field")

    # Last, and only for an otherwise valid folder, so nothing is reported twice.
    if not errors and "listing" in kind_files:
        errors.extend(
            f"{kind_files['listing'].relative_to(root)}: {e}" for e in _upload_errors(kind_files["listing"], root)
        )

    return errors


def _upload_errors(listing_file: Path, root: Path) -> list[str]:
    """What upload or the server would reject in the documents upload builds.

    The checks above read templates as written. Upload renders the ones that are
    not scripts, and the server reads what was sent, so both are repeated on it.
    Nothing is uploaded: the hasher stands in for the client.
    """
    try:
        _, offering, listing, _ = _build_service_payload(listing_file, client=ContentHasher(), catalog_dir=root)
    except Exception as exc:  # noqa: BLE001 — surface, don't crash the run
        return [str(exc)]
    return validate_required_parameter_usage(listing, offering)


def validate_spec_zip(validator: DataValidator, archive: Path, name: str | None = None) -> list[str]:
    """Validate a ``.spec.zip`` as the platform and as a folder are; return error strings.

    ``name`` is the service name its place in the catalog stands for, when it has one.
    """
    try:
        files = read_spec_zip(archive.read_bytes())
        prepared = prepare_bundle(files)
    except (ValueError, OSError) as exc:
        return [f"{archive}: {exc}"]
    errors = [f"{archive}: {kind}: {error}" for kind, found in prepared.errors.items() for error in found]
    listing_name = str(prepared.listing.get("name") or "")
    if name is not None and listing_name != name:
        errors.append(f"{archive}: listing name {listing_name!r} does not match the ZIP's path {name!r}")
    if errors or is_pooled_bundle(files):
        return errors
    # The checks a folder gets beyond the platform's, on the archive's own files.
    if any(part in ("", ".", "..") for part in listing_name.split("/")):
        return [f"{archive}: invalid service name {listing_name!r}"]
    with tempfile.TemporaryDirectory(prefix="usvc-zip-") as tmp:
        root = Path(tmp).resolve() / "specs"
        folder = root / listing_name
        for path, content in files.items():
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            (folder / path).write_bytes(content)
        return [f"{archive}: {error}" for error in validate_service_folder(validator, root, folder)]


@app.command()
def validate(
    specs_dir: Path | None = typer.Argument(
        None,
        help="Repo root, specs/ directory or .spec.zip to validate (default: current directory)",
    ),
    has_service_id: bool = typer.Option(
        False,
        "--has-service-id",
        help="Also require each service folder to have a service.json with a service_id",
    ),
) -> None:
    """Validate a repository in the flat ``specs/`` layout.

    For every service folder (one containing a ``listing.{json,toml}``):

    1. the three spec files (provider, offering, listing) are present, one
       format each, and carry no ``schema`` field;
    2. each validates against its core schema (routed by filename);
    3. ``listing.name`` equals the folder's path relative to ``specs/``.

    Pooled services (``pooled-services/<provider>/<name>/``) get the
    offline publish checks of ``validate_pooled_service_folder``.

    Each ``<name>.spec.zip`` is checked the same way, and a service written in
    two layouts is an error.

    Local templates (``templates/``) are also rendered as the platform renders
    them: the template language, a ``parameter_schema.json`` with a default for
    every parameter, a render with defaults only and one per param file, and one
    ``service_type`` per template. A template that attaches files is uploaded as
    direct JSON instead, so only its expanded specs and their files are checked,
    with a warning.
    """
    start = (specs_dir or Path.cwd()).resolve()
    if not start.exists():
        console.print(f"[red]✗[/red] Path not found: {start}")
        raise typer.Exit(1)

    root = start if start.is_file() else resolve_specs_root(start)
    console.print(f"[cyan]Validating specs in:[/cyan] {root}")
    console.print()

    schema_dir = Path(unitysvc_core.__file__).parent / "schema"
    validator = DataValidator(root, schema_dir)

    if start.is_file():
        errors = validate_spec_zip(DataValidator(start.parent, schema_dir), start)
        if errors:
            console.print(f"[red]✗ Validation failed with {len(errors)} error(s):[/red]")
            for i, error in enumerate(errors, 1):
                console.print(f"{i}. {error}", markup=False)
            raise typer.Exit(1)
        console.print("[green]✓ The ZIP is valid![/green]")
        return

    template_errors, template_warnings = check_local_templates(start)
    for warning in template_warnings:
        console.print(f"[yellow]![/yellow] {escape(warning)}")
    system_params = discover_system_param_files(start)
    folders = find_service_folders(root)
    platform_folders = find_pooled_service_folders(start)
    archives = discover_spec_zips(start)
    if not folders and not system_params and not platform_folders and not archives and not template_errors:
        console.print(
            f"[red]✗[/red] No service folders, system-template param files or pooled services found under {start}"
        )
        raise typer.Exit(1)

    validation_errors: list[str] = [*template_errors, *catalog_layout_conflicts(start)]
    for archive in archives:
        validation_errors.extend(validate_spec_zip(validator, archive, zip_service_name(archive, start)))
        if has_service_id:
            sidecar = sidecar_for_zip(archive)
            data, _ = validator.load_data_file(sidecar) if sidecar.is_file() else (None, [])
            if not isinstance(data, dict) or not data.get("service_id"):
                validation_errors.append(
                    f"{archive}: missing service_id in {sidecar.name} (run 'usvc seller specs upload' first)"
                )
    for folder in folders:
        validation_errors.extend(validate_service_folder(validator, root, folder))

        if has_service_id:
            service_file = folder / "service.json"
            data, _ = validator.load_data_file(service_file) if service_file.is_file() else (None, [])
            if not isinstance(data, dict) or not data.get("service_id"):
                rel = folder.relative_to(root).as_posix()
                validation_errors.append(
                    f"{rel}: missing service_id in service.json (run 'usvc seller specs upload' first)"
                )

    for param_file in system_params:
        validation_errors.extend(validate_system_param_file(param_file))
        if has_service_id:
            sidecar = param_file.with_name(param_file.stem + ".service.json")
            data, _ = validator.load_data_file(sidecar) if sidecar.is_file() else (None, [])
            if not isinstance(data, dict) or not data.get("service_id"):
                try:
                    rel = param_file.relative_to(start).with_suffix("").as_posix()
                except ValueError:
                    rel = param_file.with_suffix("").as_posix()
                validation_errors.append(f"{rel}: missing service_id in sidecar (run 'usvc seller specs upload' first)")

    for folder in platform_folders:
        validation_errors.extend(validate_pooled_service_folder(folder, start))
        if has_service_id and not read_pooled_service_id(folder):
            rel = folder.relative_to(start).as_posix()
            validation_errors.append(
                f"{rel}: missing service_id in {folder.name}.service.json (run 'usvc seller specs upload' first)"
            )

    if validation_errors:
        console.print(f"[red]✗ Validation failed with {len(validation_errors)} error(s):[/red]")
        console.print()
        for i, error in enumerate(validation_errors, 1):
            console.print(f"[red]{i}.[/red] {error}")
        raise typer.Exit(1)

    parts = [f"{len(folders)} service folder(s)"] if folders or not (platform_folders or archives) else []
    if archives:
        parts.append(f"{len(archives)} spec ZIP(s)")
    if platform_folders:
        parts.append(f"{len(platform_folders)} pooled service(s)")
    if system_params:
        parts.append(f"{len(system_params)} system-template param file(s)")
    console.print(f"[green]✓ All {' and '.join(parts)} are valid![/green]")
