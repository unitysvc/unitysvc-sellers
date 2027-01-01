"""``specs expand --inplace``: turn a param file into a hand-written service folder.

``specs/<name>.json`` becomes ``specs/<name>/`` (provider, offering, listing and
the files they name), ``<name>.service.json`` becomes its ``service.json``, and
the param file and its override are removed. The folder is built and validated
elsewhere first, so a service that does not render leaves the repository as it
was.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import posixpath
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import unitysvc_core
from unitysvc_core.local_template import PARAMETER_SCHEMA_FILE, load_local_template, local_parameters
from unitysvc_core.preparation import markdown_local_refs, rewrite_markdown_refs
from unitysvc_core.template_render import render_service_data, synthetic_seller_context, validate_parameters
from unitysvc_core.validator import DataValidator

from .local_templates import declared_parameters
from .params_render import (
    ParamRenderError,
    load_param_data,
    local_template_dir,
    override_file_for,
    service_name_for_param,
    sidecar_for_param,
    specs_root_for_param,
)
from .specs_layout import validate_service_folder
from .template_files import _ParameterFiles, check_rendered, prepare_parameters, prepare_template
from .template_populate import populate_from_iterator
from .utils import dump_canonical_json, inside_service, member_services_index, repository_root

_KINDS = ("provider", "offering", "listing")
# Names a referenced file may not take in the new folder.
_RESERVED_NAMES = {f"{kind}{suffix}" for kind in _KINDS for suffix in (".json", ".toml")} | {"service.json"}
# Shorthands a spec file may give a local path to.
_CONVENIENCE_FIELDS = ("logo", "terms_of_service", "instance_spec")

Documents = dict[str, dict[str, Any]]
#: ``reference -> (source file, preferred path in the folder)``
Locate = Callable[[str], tuple[Path, str]]


@dataclass
class InplaceResult:
    folder: Path
    #: The service name, when it differs from the param file's path.
    renamed_to: str | None = None
    warnings: list[str] = field(default_factory=list)


def expand_in_place(param_file: Path, *, preview: Callable[[Path], Documents] | None = None) -> InplaceResult:
    """Replace *param_file* with the service folder it renders to.

    Args:
        param_file: ``specs/<name>.json``.
        preview: Renders a param file of a platform template; needed when the
            template is not a local directory.

    Raises:
        ParamRenderError: the service cannot be expanded. Nothing was changed.
    """
    param_file = Path(os.path.abspath(param_file))
    if member_services_index(param_file.parts) is not None:
        raise ParamRenderError(
            f"{param_file.name} is a pooled-service member; a member must be created from the "
            "pooled service's template, so it cannot become a hand-written folder."
        )
    specs_root = specs_root_for_param(param_file)
    name = service_name_for_param(param_file)
    service_dir = specs_root / name
    _refuse_existing(specs_root, name, param_file)

    data = load_param_data(param_file)
    parameters = data.get("parameters") or {}
    if not isinstance(parameters, dict):
        raise ParamRenderError(f"{param_file}: parameters must be a JSON object.")

    template_dir = local_template_dir(param_file)
    if template_dir is not None:
        documents, locate = _render_local(template_dir, specs_root, name, parameters)
    else:
        if preview is None:
            raise ParamRenderError(f"{param_file}: rendering a platform template needs the platform.")
        documents = {
            kind: {k: v for k, v in body.items() if v is not None} for kind, body in preview(param_file).items()
        }
        locate = _beside_service(specs_root, service_dir)

    listing = documents["listing"]
    service_name = str(listing.get("name") or documents["offering"].get("name") or name)
    listing["name"] = service_name
    if service_name != name:
        if any(part in ("", "..") or part.startswith(".") for part in service_name.split("/")):
            raise ParamRenderError(f"the template gives an unusable service name: {service_name!r}")
        _refuse_existing(specs_root, service_name, param_file)
    target = specs_root / service_name

    with tempfile.TemporaryDirectory(prefix="usvc-inplace-") as tmp:
        root = Path(tmp).resolve() / "specs"
        built = root / service_name
        built.mkdir(parents=True)
        files = _Files(built, repository_root(service_dir), locate)
        created = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        for kind, document in documents.items():
            # Spec files require it; the platform's own payloads may leave it out.
            document["time_created"] = document.get("time_created") or created
            (built / f"{kind}.json").write_text(dump_canonical_json(files.localize(document)), encoding="utf-8")
        sidecar = sidecar_for_param(param_file)
        if sidecar.is_file():
            shutil.copyfile(sidecar, built / "service.json")

        schema_dir = Path(unitysvc_core.__file__).parent / "schema"
        errors = validate_service_folder(DataValidator(root, schema_dir), root, built)
        if errors:
            raise ParamRenderError("the expanded service is not valid:\n  " + "\n  ".join(errors))

        _replace(specs_root, built, target, [param_file, override_file_for(param_file), sidecar])

    result = InplaceResult(target, renamed_to=service_name if service_name != name else None)
    if _has_populator(specs_root.parent):
        result.warnings.append(
            "This repository has a services_populator: 'specs populate' would write the param file again "
            "and remove this folder, or mark the service deprecated. Leave this service out of the populator."
        )
    return result


def _refuse_existing(specs_root: Path, name: str, param_file: Path) -> None:
    folder = specs_root / name
    if folder.exists() or folder.is_symlink():
        raise ParamRenderError(f"{folder} already exists; it is not overwritten.")
    other = specs_root / f"{name}.json"
    if other != param_file and other.exists():
        raise ParamRenderError(f"{other} already defines the service '{name}'.")
    if inside_service(folder, specs_root):
        raise ParamRenderError(f"{folder} would be inside another service's folder.")


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def _file_paths(node: Any) -> set[str]:
    if isinstance(node, list):
        return set().union(*(_file_paths(item) for item in node))
    if not isinstance(node, dict):
        return set()
    found = set().union(*(_file_paths(value) for value in node.values()))
    if isinstance(node.get("file_path"), str):
        found.add(node["file_path"])
    return found


def _beside_service(specs_root: Path, service_dir: Path) -> Locate:
    """Files named from the service's own folder, with the shared ``docs/`` lookup."""

    def locate(ref: str) -> tuple[Path, str]:
        if "/" in ref:
            shared = specs_root.parent / "docs" / Path(ref).name
            if shared.is_file():
                return shared, shared.name
        if os.path.isabs(ref):
            raise ParamRenderError(f"absolute paths are not allowed: {ref}")
        return Path(os.path.normpath(service_dir / ref)), Path(ref).name

    return locate


def _render_local(
    template_dir: Path, specs_root: Path, name: str, parameters: dict[str, Any]
) -> tuple[Documents, Locate]:
    if not (template_dir / PARAMETER_SCHEMA_FILE).is_file():
        return _render_lenient(template_dir, specs_root, name, parameters)
    try:
        template = load_local_template(template_dir)
        values = local_parameters(template, name, declared_parameters(template.parameter_schema, name, parameters))
        if invalid := validate_parameters(template, values):
            raise ParamRenderError(f"{name}: {'; '.join(invalid)}")
        # The platform's rules, on the bodies as they are uploaded.
        shared = prepare_template(template_dir, template.parameter_schema or {})
        prepared = prepare_parameters(
            shared, template_dir, specs_root=specs_root, service_name=name, parameters=parameters
        )
        check_rendered(prepared, local_parameters(template, name, prepared.parameters))
        # The folder keeps what is rendered here, so nothing may depend on who the seller is.
        now = datetime.now(UTC)
        seller = synthetic_seller_context()
        other = {key: None if value is None else f"other-{value}" for key, value in seller.items()}
        other["secondary_contact_email"] = "other@example.com"
        rendered = render_service_data(template, values, seller, now=now)
        if rendered != render_service_data(template, values, other, now=now):
            raise ParamRenderError(
                f"{name}: the template uses seller.*, which only the platform can fill in. "
                "Give those values as parameters in the param file and try again."
            )
    except ValueError as exc:
        if isinstance(exc, ParamRenderError):
            raise
        raise ParamRenderError(f"{name}: {exc}") from exc

    own = _file_paths(parameters)
    service_files = _ParameterFiles(template_dir, specs_root, name)

    def locate(ref: str) -> tuple[Path, str]:
        if ref in shared.paths and ref not in own:
            return template_dir / ref, Path(ref).as_posix()
        return service_files._locate(ref), Path(ref).name

    return {kind: rendered[f"{kind}_data"] for kind in _KINDS}, locate


def _render_lenient(
    template_dir: Path, specs_root: Path, name: str, parameters: dict[str, Any]
) -> tuple[Documents, Locate]:
    """A local template without a ``parameter_schema.json``, rendered as the other ``specs`` commands do."""
    context = {"name": name, "provider_name": name.split("/")[0], **parameters, "service_name": name}
    output = io.StringIO()
    with tempfile.TemporaryDirectory(prefix="usvc-render-") as tmp:
        with contextlib.redirect_stdout(output):
            populate_from_iterator(
                iter([context]), templates_dir=template_dir, output_dir=Path(tmp) / "specs", deprecate_missing=False
            )
        folder = Path(tmp) / "specs" / name
        missing = [kind for kind in _KINDS if not (folder / f"{kind}.json").is_file()]
        if missing:
            raise ParamRenderError(f"{name} did not render (no {', '.join(missing)}):\n{output.getvalue().strip()}")
        documents = {kind: json.loads((folder / f"{kind}.json").read_text()) for kind in _KINDS}

    beside = _beside_service(specs_root, specs_root / name)

    def locate(ref: str) -> tuple[Path, str]:
        source, dest = beside(ref)
        if not source.is_file() and (template_dir / ref).is_file():
            return template_dir / ref, Path(ref).as_posix()
        return source, dest

    return documents, locate


# ---------------------------------------------------------------------------
# Referenced files
# ---------------------------------------------------------------------------


class _Files:
    """Copies the files a service names into its folder and points the references at the copies."""

    def __init__(self, folder: Path, boundary: Path, locate: Locate) -> None:
        self.folder = folder
        self.boundary = boundary.resolve()
        self.locate = locate
        self.copied: dict[Path, str] = {}  # source -> path in the folder
        self.taken: set[str] = set(_RESERVED_NAMES)

    def localize(self, document: dict[str, Any]) -> dict[str, Any]:
        result = self._walk(document)
        for key in _CONVENIENCE_FIELDS:
            value = result.get(key)
            if isinstance(value, str) and value and not value.startswith(("http://", "https://", "$")):
                result[key] = self._add(value)
        return result

    def _walk(self, node: Any) -> Any:
        if isinstance(node, list):
            return [self._walk(item) for item in node]
        if not isinstance(node, dict):
            return node
        return {
            key: self._add(value) if key == "file_path" and isinstance(value, str) and value else self._walk(value)
            for key, value in node.items()
        }

    def _add(self, ref: str) -> str:
        source, wanted = self.locate(ref)
        return self._copy(source, wanted, ref)

    def _check(self, source: Path, ref: str) -> Path:
        if not source.is_file():
            raise ParamRenderError(f"referenced file not found: {ref}")
        resolved = source.resolve()
        if not resolved.is_relative_to(self.boundary):
            raise ParamRenderError(f"referenced file is outside the repository: {ref}")
        return resolved

    def _free_name(self, wanted: str) -> str:
        parent, base = posixpath.split(wanted)
        stem, dot, suffix = base.partition(".")
        candidate, number = wanted, 1
        while candidate in self.taken:
            number += 1
            candidate = posixpath.join(parent, f"{stem}-{number}{dot}{suffix}")
        return candidate

    def _copy(self, source: Path, wanted: str, ref: str, *, links: bool = True) -> str:
        resolved = self._check(source, ref)
        if resolved in self.copied:
            return self.copied[resolved]
        dest = self.copied[resolved] = self._free_name(wanted)
        self.taken.add(dest)
        target = self.folder / dest
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(resolved, target)
        if links and dest.removesuffix(".j2").lower().endswith(".md"):
            self._copy_links(source, dest)
        return dest

    def _copy_links(self, source: Path, dest: str) -> None:
        """The images and files a Markdown document links, relative to it."""
        text = (self.folder / dest).read_text(encoding="utf-8")
        here = posixpath.dirname(dest) or "."
        moved: dict[str, str] = {}
        for link in markdown_local_refs(text):
            wanted = posixpath.normpath(posixpath.join(here, link))
            if posixpath.isabs(link) or wanted == ".." or wanted.startswith("../"):
                wanted = posixpath.basename(link)
            asset = self._copy(Path(os.path.normpath(source.parent / link)), wanted, link, links=False)
            written = posixpath.relpath(asset, here)
            if written != posixpath.normpath(link):
                moved[link] = written
        if moved:
            (self.folder / dest).write_text(rewrite_markdown_refs(text, moved), encoding="utf-8")


# ---------------------------------------------------------------------------
# Writing the result
# ---------------------------------------------------------------------------


def _replace(specs_root: Path, built: Path, target: Path, replaced: list[Path]) -> None:
    """Move *built* to *target* and remove *replaced*; on any failure, restore what was there."""
    new_parents = [p for p in target.parents if p.is_relative_to(specs_root) and not p.exists()]
    # Hidden, so discovery never sees a half-copied folder.
    staging = Path(tempfile.mkdtemp(prefix=".expand-", dir=specs_root))
    removed: dict[Path, bytes] = {}
    moved = False
    try:
        shutil.copytree(built, staging / "folder")
        target.parent.mkdir(parents=True, exist_ok=True)
        os.rename(staging / "folder", target)
        moved = True
        for path in replaced:
            if path.is_file():
                content = path.read_bytes()
                path.unlink()
                removed[path] = content
    except BaseException:
        for path, content in removed.items():
            path.write_bytes(content)
        if moved:
            shutil.rmtree(target, ignore_errors=True)
        for parent in new_parents:
            with contextlib.suppress(OSError):
                parent.rmdir()
        raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _has_populator(repo_root: Path) -> bool:
    for config in (repo_root / "templates" / "config.json", repo_root / "config.json"):
        try:
            if "services_populator" in json.loads(config.read_text()):
                return True
        except (OSError, ValueError, TypeError):
            continue
    return False
