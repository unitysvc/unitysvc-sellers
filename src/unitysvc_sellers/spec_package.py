"""Spec ZIPs: one service's files as one archive (unitysvc#3372).

``POST /seller/services/upload`` takes such an archive and
``GET /seller/services/{id}/download`` returns it. This module reads and writes
them, builds one from a service folder, finds them in a catalog, and computes
the fingerprint of the files a service is authored from.

The archive's root holds the provider, offering and listing files plus the
files they refer to (a pooled service also has ``member-template/``). Identity
sidecars (``service.json``) stay outside it, so one archive can be sent to
several environments.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import posixpath
import stat
import tomllib
import zipfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from unitysvc_core.preparation import (
    DiskReader,
    PreparedService,
    SpecReader,
    SpecReferenceError,
    markdown_local_refs,
    prepare_member_template,
    prepare_service,
    rewrite_markdown_refs,
)
from unitysvc_core.utils import expand_presets

from .state import canonical_digest
from .utils import (
    EXPANDED_DIRNAME,
    PACKED_DIRNAME,
    POOLED_SERVICES_DIRNAME,
    inside_service,
    is_hidden_path,
    repository_root,
)

SPEC_ZIP_SUFFIX = ".spec.zip"
MEMBER_TEMPLATE_DIR = "member-template"

# The platform's limits (unitysvc ``app/core/spec_zip.py``), applied before anything is sent.
MAX_ZIP_BYTES = 20 * 1024 * 1024
MAX_ENTRIES = 200
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_TOTAL_BYTES = 50 * 1024 * 1024
MAX_PATH_LENGTH = 512

_ENCRYPTED_FLAGS = 0x41
# Where files from outside the service's folder go in the archive.
_SHARED_DIR = "shared"
_CREDENTIAL_SUFFIXES = (".pem", ".key", ".p12", ".pfx")
# Data-file keys whose string value is a file reference.
_REFERENCE_KEYS = (
    "file_path",
    "logo",
    "terms_of_service",
    "instance_spec",
    "provider_template_file",
    "offering_template_file",
    "listing_template_file",
)


class SpecPackageError(ValueError):
    """Files that cannot be packed, or an archive the platform would not accept."""


# ---------------------------------------------------------------------------
# Reading and writing archives
# ---------------------------------------------------------------------------


def _check_path(name: str) -> str:
    path = name[:-1] if name.endswith("/") else name
    if not path or len(path) > MAX_PATH_LENGTH:
        raise SpecPackageError(f"Invalid entry name: {name[:MAX_PATH_LENGTH]!r}")
    if "\\" in path or any(ord(char) < 32 for char in path):
        raise SpecPackageError(f"Invalid characters in entry name: {name!r}")
    if path.startswith("/") or (len(path) > 1 and path[1] == ":"):
        raise SpecPackageError(f"Absolute paths are not allowed: {name!r}")
    if any(part in ("", ".", "..") for part in path.split("/")):
        raise SpecPackageError(f"Path traversal is not allowed: {name!r}")
    return path


def read_spec_zip(content: bytes) -> dict[str, bytes]:
    """``{path: bytes}`` of every file in the archive, read in memory.

    Raises:
        SpecPackageError: not a ZIP, over a limit, or holding an unsafe entry.
    """
    if len(content) > MAX_ZIP_BYTES:
        raise SpecPackageError(f"ZIP is larger than {MAX_ZIP_BYTES} bytes")
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except (zipfile.BadZipFile, ValueError, NotImplementedError) as exc:
        raise SpecPackageError(f"Not a valid ZIP file: {exc}") from exc

    result: dict[str, bytes] = {}
    with archive:
        entries = archive.infolist()
        if len(entries) > MAX_ENTRIES:
            raise SpecPackageError(f"ZIP has more than {MAX_ENTRIES} entries")
        seen: set[str] = set()
        total = 0
        for info in entries:
            path = _check_path(info.orig_filename)
            if info.flag_bits & _ENCRYPTED_FLAGS:
                raise SpecPackageError(f"Encrypted entries are not allowed: {path}")
            if stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG, stat.S_IFDIR):
                raise SpecPackageError(f"Symlinks and special files are not allowed: {path}")
            if path in seen:
                raise SpecPackageError(f"Duplicate entry: {path}")
            seen.add(path)
            if info.is_dir():
                continue
            if info.file_size > MAX_FILE_BYTES:
                raise SpecPackageError(f"{path} is larger than {MAX_FILE_BYTES} bytes")
            total += info.file_size
            if total > MAX_TOTAL_BYTES:
                raise SpecPackageError(f"Files exceed {MAX_TOTAL_BYTES} bytes uncompressed")
            try:
                with archive.open(info) as entry:
                    data = entry.read(MAX_FILE_BYTES + 1)
            except Exception as exc:  # bad CRC, unknown compression, truncation
                raise SpecPackageError(f"Cannot read {path}: {exc}") from exc
            if len(data) != info.file_size:
                raise SpecPackageError(f"Cannot read {path}: size does not match")
            result[path] = data

    for path in seen:
        parent = posixpath.dirname(path)
        while parent:
            if parent in result:
                raise SpecPackageError(f"{parent} is both a file and a folder")
            parent = posixpath.dirname(parent)
    return result


def write_spec_zip(files: Mapping[str, bytes]) -> bytes:
    """A ZIP of ``files``; the same files always give the same bytes."""
    if len(files) > MAX_ENTRIES:
        raise SpecPackageError(f"ZIP would have more than {MAX_ENTRIES} entries")
    for path, content in files.items():
        _check_path(path)
        if len(content) > MAX_FILE_BYTES:
            raise SpecPackageError(f"{path} is larger than {MAX_FILE_BYTES} bytes")
    if sum(map(len, files.values())) > MAX_TOTAL_BYTES:
        raise SpecPackageError(f"Files exceed {MAX_TOTAL_BYTES} bytes uncompressed")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path in sorted(files):
            info = zipfile.ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(info, files[path])
    content = buffer.getvalue()
    if len(content) > MAX_ZIP_BYTES:
        raise SpecPackageError(f"ZIP is larger than {MAX_ZIP_BYTES} bytes")
    return content


class ZipSpecReader:
    """``unitysvc_core.preparation.SpecReader`` over an archive's files, as the platform reads them."""

    def __init__(self, files: Mapping[str, bytes]) -> None:
        self.files = files

    @staticmethod
    def _locate(path: str) -> str | None:
        if path.startswith("/"):
            return None
        normalized = posixpath.normpath(path)
        if normalized == ".." or normalized.startswith("../"):
            return None
        return normalized

    def read(self, path: str) -> bytes:
        normalized = self._locate(path)
        if normalized is None:
            raise SpecReferenceError(f"Reference leads outside the ZIP: {path}")
        try:
            return self.files[normalized]
        except KeyError:
            raise FileNotFoundError(path) from None

    def exists(self, path: str) -> bool:
        return self._locate(path) in self.files


def is_pooled_bundle(files: Mapping[str, bytes]) -> bool:
    """Whether the archive is a pooled service (it carries its member template)."""
    return f"{MEMBER_TEMPLATE_DIR}/template.json" in files


def check_root_entries(files: Iterable[str]) -> None:
    """Refuse the identity sidecars the platform does not accept in an archive."""
    refused = sorted(
        path
        for path in files
        if ("/" not in path and path.endswith("service.json")) or path == f"{MEMBER_TEMPLATE_DIR}/template_id.json"
    )
    if refused:
        raise SpecPackageError(f"Identity sidecars are not spec files: {', '.join(refused)}")


def prepare_bundle(files: Mapping[str, bytes], *, validate: bool = True) -> PreparedService:
    """Prepare an archive's service as the platform will."""
    check_root_entries(files)
    return prepare_service(
        ZipSpecReader(files), validate=validate, platform_service=validate and is_pooled_bundle(files)
    )


def bundle_service_name(files: Mapping[str, bytes]) -> str | None:
    """The service name in an archive's listing (else offering), or None when unreadable."""
    for kind in ("listing", "offering"):
        for suffix in (".json", ".toml"):
            content = files.get(kind + suffix)
            if content is None:
                continue
            try:
                data = _parse(kind + suffix, content)
            except ValueError:
                return None
            if isinstance(data, dict) and data.get("name"):
                return str(data["name"])
    return None


# ---------------------------------------------------------------------------
# Catalog layout
# ---------------------------------------------------------------------------


def zip_service_name(path: Path, root: Path) -> str:
    """The name ``<name>.spec.zip`` stands for: its path under ``specs/`` (else under ``root``)."""
    path = Path(os.path.abspath(path))
    base = next((p for p in path.parents if p.name == "specs"), Path(os.path.abspath(root)))
    relative = path.relative_to(base).as_posix() if path.is_relative_to(base) else path.name
    return relative.removesuffix(SPEC_ZIP_SUFFIX).removesuffix(".zip")


def sidecar_for_zip(path: Path) -> Path:
    """``<name>.service.json`` beside ``<name>.spec.zip``."""
    stem = path.name.removesuffix(SPEC_ZIP_SUFFIX).removesuffix(".zip")
    return path.with_name(f"{stem}.service.json")


def specs_root(data_dir: Path) -> Path:
    for candidate in (data_dir / "specs", data_dir / "services" / "specs"):
        if candidate.is_dir():
            return candidate
    return data_dir


def is_catalog_zip(path: Path, root: Path) -> bool:
    """Whether a ``.spec.zip`` at ``path``, under the ``specs_root`` ``root``, is a service of the catalog."""
    if not path.name.endswith(SPEC_ZIP_SUFFIX) or not path.is_relative_to(root):
        return False
    parts = path.relative_to(root).parts
    if is_hidden_path(path, root) or POOLED_SERVICES_DIRNAME in parts:
        return False
    return parts[0] not in (PACKED_DIRNAME, EXPANDED_DIRNAME) and not inside_service(path, root)


def discover_spec_zips(data_dir: Path) -> list[Path]:
    """Every ``<name>.spec.zip`` of the catalog under ``data_dir``.

    Other ZIPs are ignored, as are those inside a service's folder and in the
    ``packed/`` and ``expanded/`` output trees.
    """
    root = specs_root(Path(data_dir))
    return sorted(p for p in root.rglob(f"*{SPEC_ZIP_SUFFIX}") if p.is_file() and is_catalog_zip(p, root))


def find_layout_conflicts(layouts: Iterable[tuple[str, str, Path]]) -> list[str]:
    """Errors for services written in more than one way.

    ``layouts`` holds ``(service name, layout, path)``. Two folders with one
    name are left to ``specs validate``, which checks a folder's name.
    """
    by_name: dict[str, dict[Path, str]] = {}
    for name, layout, path in layouts:
        by_name.setdefault(name, {})[path] = layout
    errors: list[str] = []
    for name, found in sorted(by_name.items()):
        kinds = set(found.values())
        if len(found) > 1 and (len(kinds) > 1 or kinds == {"ZIP"}):
            where = ", ".join(f"{layout} {path}" for path, layout in sorted(found.items()))
            errors.append(f"service '{name}' has two layouts ({where}); keep one")
    return errors


# ---------------------------------------------------------------------------
# The files a service is authored from
# ---------------------------------------------------------------------------


class _RecordingReader:
    """A :class:`SpecReader` that keeps every file read through it."""

    def __init__(self, reader: SpecReader) -> None:
        self.reader = reader
        self.files: dict[str, bytes] = {}

    def read(self, path: str) -> bytes:
        content = self.reader.read(path)
        self.files[posixpath.normpath(path)] = content
        return content

    def exists(self, path: str) -> bool:
        return self.reader.exists(path)


@dataclass
class ServiceInputs:
    """One folder's service as read from disk."""

    root: Path
    #: The service's folder, relative to ``root``.
    service_dir: str
    #: ``{path relative to root: bytes}`` of the entry files and everything they refer to.
    files: dict[str, bytes]
    prepared: PreparedService

    @property
    def name(self) -> str:
        return str(self.prepared.listing.get("name") or posixpath.basename(self.service_dir))


def read_service_inputs(
    service_dir: Path,
    *,
    catalog_dir: Path | None = None,
    listing_file: str | None = None,
    pooled: bool = False,
) -> ServiceInputs:
    """Read a service folder, recording the files it depends on. Writes and sends nothing."""
    service_dir = Path(os.path.abspath(service_dir))
    root = repository_root(service_dir, catalog_dir).resolve()
    relative = service_dir.resolve().relative_to(root).as_posix()
    relative = "" if relative == "." else relative
    reader = _RecordingReader(DiskReader(root))
    prepared = prepare_service(reader, relative, listing_file=listing_file, validate=False)
    if pooled:
        prepare_member_template(reader, posixpath.join(relative, MEMBER_TEMPLATE_DIR), name=service_dir.name)
    return ServiceInputs(root, relative, reader.files, prepared)


def _parse(name: str, content: bytes) -> Any:
    text = content.decode("utf-8")
    return tomllib.loads(text) if name.endswith(".toml") else json.loads(text)


def _preset_sentinels(node: Any) -> Iterable[dict[str, Any]]:
    if isinstance(node, dict):
        if any(key in node for key in ("$doc_preset", "$file_preset")):
            yield node
            return
        node = list(node.values())
    if isinstance(node, list):
        for item in node:
            yield from _preset_sentinels(item)


def _hash_preset_files(node: Any) -> Any:
    """Replace a preset's machine-specific file paths with the hashes of the files."""
    if isinstance(node, dict):
        return {key: _hash_preset_files(value) for key, value in node.items()}
    if isinstance(node, list):
        return [_hash_preset_files(item) for item in node]
    if isinstance(node, str) and os.path.isabs(node) and os.path.isfile(node):
        return hashlib.sha256(Path(node).read_bytes()).hexdigest()
    return node


def resolved_presets(files: Mapping[str, bytes]) -> list[Any]:
    """What the ``$doc_preset`` / ``$file_preset`` references in ``files`` expand to here.

    A preset is an external reference that may resolve to another version after
    an upgrade, which changes what the SDK sends.
    """
    resolved: list[Any] = []
    for path in sorted(files):
        if not path.endswith((".json", ".toml")):
            continue
        try:
            data = _parse(path, files[path])
        except ValueError:
            continue
        for sentinel in _preset_sentinels(data):
            resolved.append(_hash_preset_files(expand_presets(sentinel)))
    return resolved


def input_digest(method: str, files: Mapping[str, bytes], *, presets: list[Any] | None = None) -> str:
    """The fingerprint of a service: how it is sent, and the exact bytes and paths it is authored as."""
    content: dict[str, Any] = {
        "method": method,
        "files": {path: hashlib.sha256(data).hexdigest() for path, data in files.items()},
    }
    if presets:
        content["presets"] = presets
    return canonical_digest(content)


# ---------------------------------------------------------------------------
# Packing
# ---------------------------------------------------------------------------


def _refuse_private(root: Path, path: str) -> None:
    """Refuse to pack a credential, a hidden file or an identity sidecar."""
    resolved = (root / path).resolve()
    real = resolved.relative_to(root).as_posix() if resolved.is_relative_to(root) else path
    for candidate in (path, real):
        parts = candidate.split("/")
        name = parts[-1].lower()
        if any(part.startswith(".") for part in parts) or name.endswith(_CREDENTIAL_SUFFIXES):
            raise SpecPackageError(f"{path}: hidden and credential files are never packed; remove the reference")
        if name == "service.json" or name.endswith(".service.json") or name == "template_id.json":
            raise SpecPackageError(f"{path}: identity sidecars are never packed; remove the reference")


def _archive_names(inputs: ServiceInputs) -> dict[str, str]:
    """``{path relative to root: path in the archive}``."""
    prefix = f"{inputs.service_dir}/" if inputs.service_dir else ""
    names = {path: path.removeprefix(prefix) for path in inputs.files if path.startswith(prefix)}
    outside = sorted(set(inputs.files) - set(names))
    shared, number = _SHARED_DIR, 1
    taken = set(names.values())
    # Files from outside keep their places relative to each other, under one folder of their own.
    while outside and any(name == shared or name.startswith(f"{shared}/") for name in taken):
        number += 1
        shared = f"{_SHARED_DIR}-{number}"
    names.update({path: f"{shared}/{path}" for path in outside})
    return names


def _data_references(node: Any) -> Iterable[str]:
    if isinstance(node, dict):
        for key, value in node.items():
            if key in _REFERENCE_KEYS and isinstance(value, str):
                yield value
            else:
                yield from _data_references(value)
    elif isinstance(node, list):
        for item in node:
            yield from _data_references(item)


def _new_references(
    references: Iterable[str], old_base: str, new_base: str, names: Mapping[str, str]
) -> dict[str, str]:
    """``{reference as written: reference to use in the archive}`` for those that must change."""
    changes: dict[str, str] = {}
    for ref in references:
        if not ref or "://" in ref or os.path.isabs(ref):
            continue
        target = names.get(posixpath.normpath(posixpath.join(old_base, ref)))
        if target is None or posixpath.normpath(posixpath.join(new_base, ref)) == target:
            continue
        changes[ref] = posixpath.relpath(target, new_base or ".")
    return changes


def _replace_literals(path: str, text: str, changes: Mapping[str, str]) -> str:
    """Replace the quoted strings in a data file, leaving the rest of its bytes as written."""
    for old, new in changes.items():
        written = json.dumps(old, ensure_ascii=False)
        literals = [written, json.dumps(old), written.replace("/", "\\/")]
        if path.endswith(".toml"):
            literals.append(f"'{old}'")
        found = [literal for literal in literals if literal in text]
        if not found:
            raise SpecPackageError(f"{path}: cannot rewrite the reference {old!r}; write it as a plain string")
        for literal in found:
            text = text.replace(literal, json.dumps(new, ensure_ascii=False))
    return text


def _without_paths(node: Any) -> Any:
    if isinstance(node, dict):
        return {key: _without_paths(value) for key, value in node.items() if key != "file_path"}
    if isinstance(node, list):
        return [_without_paths(item) for item in node]
    return node


def pack_service(service_dir: Path, *, catalog_dir: Path | None = None, pooled: bool = False) -> dict[str, bytes]:
    """The files of a service folder's archive. The folder is not touched.

    Only the entry files and what they depend on are taken. A file from outside
    the folder is copied in, and references to it are rewritten in the copy.
    """
    inputs = read_service_inputs(service_dir, catalog_dir=catalog_dir, pooled=pooled)
    for path in inputs.files:
        _refuse_private(inputs.root, path)
    names = _archive_names(inputs)

    entry_files = {
        posixpath.join(inputs.service_dir, f"{kind}{suffix}")
        for kind in ("provider", "offering", "listing")
        for suffix in (".json", ".toml")
    }
    member_dir = posixpath.join(inputs.service_dir, MEMBER_TEMPLATE_DIR)
    packed: dict[str, bytes] = {}
    for path, content in inputs.files.items():
        name = names[path]
        changes: dict[str, str] = {}
        if path in entry_files or path == f"{member_dir}/template.json":
            # A data file's references start at its folder, which is the service's (or the template's).
            changes = _new_references(
                _data_references(_parse(path, content)), posixpath.dirname(path), posixpath.dirname(name), names
            )
            if changes:
                content = _replace_literals(path, content.decode("utf-8"), changes).encode("utf-8")
        elif path.lower().endswith(".md"):
            try:
                text = content.decode("utf-8")
            except UnicodeDecodeError:
                text = ""
            changes = _new_references(
                markdown_local_refs(text), posixpath.dirname(path), posixpath.dirname(name), names
            )
            if changes:
                content = rewrite_markdown_refs(text, changes).encode("utf-8")
        packed[name] = content

    check_root_entries(packed)
    try:
        prepared = prepare_bundle(packed, validate=False)
    except ValueError as exc:
        raise SpecPackageError(f"{service_dir}: the packed files do not prepare: {exc}") from exc
    before = inputs.prepared
    # The same service must come out of the archive as out of the folder.
    if set(before.documents) != set(prepared.documents) or any(
        _without_paths(getattr(before, kind)) != _without_paths(getattr(prepared, kind))
        for kind in ("provider", "offering", "listing")
    ):
        raise SpecPackageError(f"{service_dir}: a shared file reference could not be rewritten for the ZIP")
    return packed
