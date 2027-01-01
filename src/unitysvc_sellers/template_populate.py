"""
Template-based service population utilities.

This module provides utilities for populating services using Jinja2 templates
instead of the DataBuilder APIs. This approach separates data from structure.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from jinja2 import Environment, FileSystemLoader
from unitysvc_core.template_render import merge_mappings

from .utils import dump_canonical_json

if TYPE_CHECKING:
    pass


def populate_from_iterator(
    iterator: Iterator[dict],
    templates_dir: str | Path,
    output_dir: str | Path,
    offering_template: str = "offering.json.j2",
    listing_template: str = "listing.json.j2",
    filter_func: Callable[[dict], bool] | None = None,
    dry_run: bool = False,
    deprecate_missing: bool = True,
    provider_template: str = "provider.json",
    docs_dir: str | Path | None = None,
    shipped: Path | None = None,
) -> dict:
    """
    Populate services from an iterator of model dictionaries.

    Renders Jinja2 templates with each dictionary from the iterator and writes
    the resulting ``offering.json`` + ``listing.json`` into a self-contained
    service folder under the flat ``specs/`` layout (#1263). When the templates
    directory holds a static ``provider.json`` it is copied into every folder
    too, so each service folder is independently valid.

    The folder path is the service name verbatim — ``/`` is preserved, so a
    name like ``deepseek/some-model`` nests as ``output_dir/deepseek/some-model``
    and matches the service's ``listing.name``. Only filesystem-hostile
    characters (``:``) are sanitised.

    Args:
        iterator: Yields dicts with template variables. Each **must** carry
            ``service_name`` — the service's name, which is also its folder
            path (e.g. ``"deepseek/some-model"`` →
            ``output_dir/deepseek/some-model/``) and its ``listing.name``.
            The same contract :func:`write_params_from_iterator` takes, so one
            populator can emit either shape without changing its iterator.
        templates_dir: Directory containing .j2 templates (and optional provider.json).
        output_dir: Directory to write services (creates {name}/ subdirs, nested).
        offering_template: Filename of offering template (default: offering.json.j2).
        listing_template: Filename of listing template (default: listing.json.j2).
        filter_func: Optional function that takes a model dict and returns True to
            include it, False to skip. Useful for filtering without modifying iterator.
        dry_run: If True, don't write files, just report what would happen.
        deprecate_missing: If True (default), mark services that exist locally but
            are no longer in the iterator as deprecated (sets status="deprecated").
        provider_template: Filename of the static provider definition copied into
            each service folder (default: provider.json). Skipped if absent.
        docs_dir: Directory holding shared document templates referenced by a
            listing's ``documents[*].file_path``. Any rendered file_path that is
            not a bare basename (i.e. escapes the service folder) is localized:
            the source ``docs_dir/<basename>`` is copied into the folder and the
            file_path rewritten to the basename, so each folder is self-contained.
            Defaults to ``output_dir/../docs`` when that directory exists.

    Returns:
        Stats dict: {"total": N, "written": N, "skipped": N, "filtered": N, "errors": N, "deprecated": N}

    Example:
        >>> def iter_models():
        ...     yield {"service_name": "acme/model-1", "service_type": "llm", ...}
        ...     yield {"service_name": "acme/model-2", "service_type": "llm", ...}
        >>> populate_from_iterator(iter_models(), "templates", "specs")
    """
    templates_dir = Path(templates_dir)
    output_dir = Path(output_dir)

    # Resolve the shared docs directory (default: <repo>/docs next to specs/).
    if docs_dir is not None:
        docs_dir = Path(docs_dir)
    else:
        default_docs = output_dir.parent / "docs"
        docs_dir = default_docs if default_docs.is_dir() else None

    # Load the static provider definition once (copied into every folder so each
    # service folder is self-contained). Absent -> skip provider writes.
    provider_data: dict | None = None
    provider_path = templates_dir / provider_template
    if provider_path.exists():
        try:
            provider_data = json.loads(provider_path.read_text())
        except (json.JSONDecodeError, OSError) as e:
            print(f"  Warning: could not read {provider_path.name}: {e}")

    # Track existing services before iteration (for deprecation). Folders nest
    # arbitrarily deep, so key each by its path relative to output_dir.
    existing_services: set[str] = set()
    if deprecate_missing and output_dir.exists():
        existing_services = {
            offering.parent.relative_to(output_dir).as_posix() for offering in output_dir.rglob("offering.json")
        }

    updated_services: set[str] = set()

    # Set up Jinja2 environment
    env = Environment(
        loader=FileSystemLoader(templates_dir),
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    # The platform's template language has this filter; Jinja does not.
    env.filters["merge"] = merge_mappings

    # Load templates
    offering_tpl = env.get_template(offering_template)
    listing_tpl = env.get_template(listing_template)

    stats = {"total": 0, "written": 0, "skipped": 0, "filtered": 0, "errors": 0, "deprecated": 0}

    for model_data in iterator:
        stats["total"] += 1

        # The service name is the identity, and it is also the path. Required,
        # with no alternate key: both writers in this package take the same
        # contract, so a populator can choose its output shape (expanded folders
        # here, param files in write_params_from_iterator) without touching the
        # iterator.
        service_name = model_data.get("service_name")
        if not service_name:
            raise ValueError(
                "iterator yielded a service with no 'service_name'. Every "
                "populate script must state it explicitly; it is the service's "
                "identity and its path under specs/. Offending entry: "
                f"{sorted(model_data)[:8]}"
            )

        # Apply filter if provided
        if filter_func is not None and not filter_func(model_data):
            stats["filtered"] += 1
            continue

        # Folder path = the service name verbatim (nesting preserved). A name
        # the filesystem cannot hold as-is would split path from name, and
        # every later match between the two — deprecation included — would
        # silently miss.
        dir_name = _sanitize_dirname(service_name)
        if dir_name != service_name:
            raise ValueError(
                f"service name {service_name!r} is not usable as a path (it "
                f"would be written as {dir_name!r}). The service name must "
                "equal its location under specs/; normalise it in the populate "
                "script instead."
            )
        service_dir = output_dir / dir_name

        # Track this service as updated (for deprecation logic)
        updated_services.add(dir_name)

        try:
            # Render templates
            offering_json = offering_tpl.render(**model_data)
            listing_json = listing_tpl.render(**model_data)

            # Parse to validate JSON and normalize formatting
            offering_data = json.loads(offering_json)
            listing_data = json.loads(listing_json)

            if dry_run:
                print(f"  Would write: {dir_name}/")
                stats["written"] += 1
                continue

            # Create directory
            service_dir.mkdir(parents=True, exist_ok=True)

            # Localize externally-referenced doc templates into the folder
            # (copies sources in, rewrites file_path to basename in listing_data).
            _localize_docs(listing_data, service_dir, docs_dir, shipped)

            # Smart write (skip if unchanged, preserve time_created)
            offering_written = _smart_write_json(
                service_dir / "offering.json",
                offering_data,
            )
            listing_written = _smart_write_json(
                service_dir / "listing.json",
                listing_data,
            )
            # Copy the static provider definition in (own time_created preserved).
            if provider_data is not None:
                _smart_write_json(service_dir / "provider.json", dict(provider_data))

            if offering_written or listing_written:
                stats["written"] += 1
            else:
                stats["skipped"] += 1

        except json.JSONDecodeError as e:
            print(f"  Error: Invalid JSON for {service_name}: {e}")
            stats["errors"] += 1
        except Exception as e:
            print(f"  Error processing {service_name}: {e}")
            stats["errors"] += 1

    # Deprecate services no longer in upstream
    if deprecate_missing and not dry_run:
        missing_services = existing_services - updated_services
        for service_name in sorted(missing_services):
            service_dir = output_dir / service_name
            if _deprecate_service(service_dir):
                stats["deprecated"] += 1
                print(f"  Deprecated: {service_name}")

    print(
        f"\nDone! Total: {stats['total']}, Written: {stats['written']}, "
        f"Skipped: {stats['skipped']}, Filtered: {stats['filtered']}, "
        f"Errors: {stats['errors']}, Deprecated: {stats['deprecated']}"
    )

    return stats


def _localize_docs(listing_data: dict, service_dir: Path, docs_dir: Path | None, shipped: Path | None = None) -> None:
    """Make a listing's document references self-contained.

    For every ``documents[*].file_path`` that is not already a bare basename
    (i.e. it escapes the service folder with ``/`` or ``..``), copy the source
    ``docs_dir/<basename>`` into the folder and rewrite the file_path to the
    basename. No-op when ``docs_dir`` is None or the source is missing — the
    file_path is left untouched so the caller can spot a dangling reference.
    A different file of that name in ``shipped`` keeps it; the copy is numbered.
    """
    if docs_dir is None:
        return
    documents = listing_data.get("documents")
    if not isinstance(documents, dict):
        return
    for doc in documents.values():
        if not isinstance(doc, dict):
            continue
        file_path = doc.get("file_path")
        if not isinstance(file_path, str) or "/" not in file_path:
            continue
        basename = Path(file_path).name
        src = docs_dir / basename
        if not src.is_file():
            print(f"  Warning: doc source not found, leaving reference as-is: {file_path}")
            continue
        name = basename
        if shipped is not None and (shipped / name).is_file() and (shipped / name).read_bytes() != src.read_bytes():
            stem, dot, suffix = basename.partition(".")
            name = f"{stem}-2{dot}{suffix}"
        shutil.copyfile(src, service_dir / name)
        doc["file_path"] = name


def _sanitize_dirname(name: str) -> str:
    """Convert a service name to a folder path, preserving ``/`` nesting.

    Only filesystem-hostile characters are replaced; ``/`` is kept so
    ``org/model`` names nest naturally and the folder path equals the
    service's ``listing.name``.
    """
    return name.strip("/").replace(":", "_")


def _smart_write_json(path: Path, data: dict) -> bool:
    """
    Write JSON file only if content changed (ignoring time_created).

    Preserves original time_created if file exists and content is different.
    Adds time_created if not present.

    Returns:
        True if file was written, False if skipped (unchanged).
    """
    path = Path(path)

    # Check existing file
    if path.exists():
        try:
            existing = json.loads(path.read_text())

            # Compare without time_created
            existing_cmp = {k: v for k, v in existing.items() if k != "time_created"}
            new_cmp = {k: v for k, v in data.items() if k != "time_created"}

            if existing_cmp == new_cmp:
                return False  # No changes

            # Preserve original time_created
            if "time_created" in existing:
                data["time_created"] = existing["time_created"]

        except (json.JSONDecodeError, OSError):
            pass

    # Add time_created if not present
    if "time_created" not in data:
        data["time_created"] = datetime.now(UTC).isoformat().replace("+00:00", "Z")

    # Write file with consistent formatting (sorted keys for deterministic output)
    path.write_text(dump_canonical_json(data))
    return True


def _deprecate_service(service_dir: Path) -> bool:
    """
    Mark a service as deprecated by setting ``status="deprecated"`` on both its
    ``offering.json`` and ``listing.json`` (whichever exist).

    Args:
        service_dir: Path to the service directory.

    Returns:
        True if any file was newly deprecated, False if already deprecated or error.
    """
    changed = False
    for fname in ("offering.json", "listing.json"):
        path = service_dir / fname
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        if data.get("status") == "deprecated":
            continue
        data["status"] = "deprecated"
        path.write_text(dump_canonical_json(data))
        changed = True

    return changed
