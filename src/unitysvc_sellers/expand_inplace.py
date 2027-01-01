"""``specs expand --inplace``: turn a param file into a hand-written service folder.

``specs/<name>.json`` becomes ``specs/<name>/`` (provider, offering, listing and
the files they name), ``<name>.service.json`` becomes its ``service.json``, and
the param file and its override are removed. The folder is built and validated
elsewhere first, so a service that does not render leaves the repository as it
was. Writing it follows :mod:`unitysvc_sellers.expand_output`.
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
from typing import Any, cast

import unitysvc_core
from jinja2 import Environment, TemplateSyntaxError, meta
from unitysvc_core.local_template import PARAMETER_SCHEMA_FILE, load_local_template, local_parameters
from unitysvc_core.preparation import markdown_local_refs, rewrite_markdown_refs
from unitysvc_core.template_render import (
    TemplateSpec,
    merge_mappings,
    render_service_data,
    synthetic_seller_context,
    validate_parameters,
)
from unitysvc_core.validator import DataValidator

from .expand_output import (
    ExpandError,
    Plan,
    apply,
    plan_writes,
    refuse_linked_catalog_dir,
    refuse_symlinks,
    rendered_files,
)
from .local_templates import declared_parameters
from .params_render import (
    ParamRenderError,
    hidden_services,
    load_param_data,
    local_template_dir,
    override_file_for,
    service_name_for_param,
    sidecar_for_param,
    specs_root_for_param,
)
from .spec_package import sidecar_for_zip
from .specs_layout import validate_service_folder
from .template_files import BODY_FILES, _Files, _ParameterFiles, check_rendered, prepare_parameters, prepare_template
from .template_populate import populate_from_iterator
from .upload import _build_service_payload, catalog_layouts
from .utils import (
    MEMBER_SERVICES_DIRNAMES,
    POOLED_SERVICES_DIRNAME,
    dump_canonical_json,
    inside_service,
    member_services_index,
    repository_root,
)

_KINDS = ("provider", "offering", "listing")
# Stands for a named file while a template is rendered, so that who named it is not lost.
_TOKEN = "usvc-file:"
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


def expand_in_place(
    param_file: Path, *, preview: Callable[[Path], Documents] | None = None, force: bool = False
) -> InplaceResult:
    """Replace *param_file* with the service folder it renders to.

    Args:
        param_file: ``specs/<name>.json``.
        preview: Renders a param file of a platform template; needed when the
            template is not a local directory.
        force: Replace files and other layouts of the service that are in the
            way. Files already holding what would be written need no force.

    Raises:
        ParamRenderError, ExpandError: the service cannot be expanded. Nothing was changed.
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
    refuse_linked_catalog_dir(specs_root)
    sidecar = sidecar_for_param(param_file)
    own_files = [param_file, override_file_for(param_file), sidecar]
    for path in own_files:
        refuse_symlinks(specs_root, path)
        # It is read, then removed: anything but a file would be lost.
        if (path.exists() or path.is_symlink()) and not path.is_file():
            raise ParamRenderError(f"{path} is not a file; nothing was changed.")
    _check_target(specs_root, service_dir, param_file)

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
    target = specs_root / service_name
    _check_target(specs_root, target, param_file)
    others = _other_layouts(specs_root, {name, service_name}, param_file, target)

    warnings: list[str] = []
    with tempfile.TemporaryDirectory(prefix="usvc-inplace-") as tmp:
        root = Path(tmp).resolve() / "specs"
        built = Path(tmp).resolve() / "rendered"
        built.mkdir(parents=True)
        files = _Copier(built, repository_root(service_dir), locate)
        created = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        for kind, document in documents.items():
            # Spec files require it; the platform's own payloads may leave it out.
            document["time_created"] = document.get("time_created") or created
            (built / f"{kind}.json").write_text(dump_canonical_json(files.localize(document)), encoding="utf-8")
        if sidecar.is_file():
            shutil.copyfile(sidecar, built / "service.json")

        plan = plan_writes(built, target, specs_root)
        plan.conflicts += [p for p in others if p not in plan.conflicts]
        plan.check(force=force)

        # What the folder will be: its other files stay.
        folder = root / service_name
        if target.is_dir():
            shutil.copytree(target, folder, symlinks=True)
        _overlay(plan, target, folder)
        schema_dir = Path(unitysvc_core.__file__).parent / "schema"
        errors = validate_service_folder(DataValidator(root, schema_dir), root, folder)
        if errors:
            raise ParamRenderError("the expanded service is not valid:\n  " + "\n  ".join(errors))
        warnings += _extra_file_warnings(root, folder, set(rendered_files(built)))

        apply(plan, specs_root, remove=own_files)

    if _has_populator(specs_root.parent):
        warnings.append(
            "This repository has a services_populator: 'specs populate' would write the param file again "
            "and remove this folder, or mark the service deprecated. Leave this service out of the populator."
        )
    return InplaceResult(target, renamed_to=service_name if service_name != name else None, warnings=warnings)


def _overlay(plan: Plan, target: Path, folder: Path) -> None:
    """Make the copy *folder* of *target* what *target* will be."""
    folder.mkdir(parents=True, exist_ok=True)
    for source, dest in plan.writes:
        copy = folder / dest.relative_to(target)
        for parent in copy.parents:
            if parent.is_relative_to(folder) and parent.is_file():
                parent.unlink()
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.unlink(missing_ok=True)  # never write through a link
        shutil.copyfile(source, copy)


def _extra_file_warnings(root: Path, folder: Path, written: set[str]) -> list[str]:
    """A warning when files already in the folder change what the service uploads."""
    extras = [rel for rel in rendered_files(folder) if rel not in written]
    if not extras:
        return []
    alone = root.parent / "alone" / "specs" / folder.relative_to(root)
    for rel in written:
        (alone / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(folder / rel, alone / rel)

    def payload(service: Path, catalog: Path) -> Any:
        return _build_service_payload(service / "listing.json", catalog_dir=catalog)

    if payload(folder, root) == payload(alone, root.parent / "alone" / "specs"):
        return []
    return [f"Files that were already in the folder change what is uploaded: {', '.join(extras)}"]


def _check_target(specs_root: Path, folder: Path, param_file: Path) -> None:
    """Refuse a folder that cannot hold the service, whatever ``force`` says."""
    refuse_symlinks(specs_root, folder)
    if folder.is_symlink():
        raise ExpandError(f"{folder} is a symlink; nothing was changed.")
    if inside_service(folder, specs_root):
        raise ParamRenderError(f"{folder} would be inside another service's folder.")
    if param_file.is_relative_to(folder):
        raise ParamRenderError(f"{folder} holds the param file itself.")
    # The folder becomes a service, which would hide anything defined below it.
    if found := hidden_services(folder):
        raise ParamRenderError(f"{folder} holds other services ({found[0]}); nothing was changed.")


def _other_layouts(specs_root: Path, names: set[str], param_file: Path, target: Path) -> list[Path]:
    """What else in the catalog defines this service: to be removed with ``force``.

    Only something under ``specs/`` can be removed.
    """
    repo_root = specs_root.parent.parent if specs_root.parent.name == "services" else specs_root.parent
    trees = [specs_root]
    for base in (repo_root, repo_root / "services"):
        trees += [
            base / tree for tree in (*MEMBER_SERVICES_DIRNAMES, POOLED_SERVICES_DIRNAME) if (base / tree).is_dir()
        ]
    layouts = [found for tree in trees for found in catalog_layouts(tree)]
    own_sidecar = sidecar_for_param(param_file)

    others: list[Path] = []
    for name, layout, path in layouts:
        if name not in names or path in (param_file, target):
            continue
        if not path.is_relative_to(specs_root) or param_file.is_relative_to(path) or target.is_relative_to(path):
            raise ParamRenderError(f"the service '{name}' is already written as a {layout}: {path}")
        refuse_symlinks(specs_root, path)
        found = [path]
        if layout == "param file":
            found += [override_file_for(path), sidecar_for_param(path)]
        elif layout == "ZIP":
            found.append(sidecar_for_zip(path))
        for extra in found:
            if extra != path and extra.is_dir() and not extra.is_symlink():
                raise ParamRenderError(f"{extra} is not a file; nothing was changed.")
        others += [p for p in found if (p.exists() or p.is_symlink()) and p not in (others + [param_file, own_sidecar])]
    return others


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def _reads_seller(sources: list[str], loader_root: Path) -> bool:
    """Whether any of these Jinja sources, or a file one includes, reads ``seller``."""
    env = Environment()
    env.filters["merge"] = merge_mappings
    seen: set[str] = set()
    while sources:
        try:
            tree = env.parse(sources.pop())
        except TemplateSyntaxError:
            continue  # rendering reports it
        if "seller" in meta.find_undeclared_variables(tree):
            return True
        for name in meta.find_referenced_templates(tree):
            if name is None:
                return True  # a computed include could be anything
            if name not in seen and (loader_root / name).is_file():
                seen.add(name)
                sources.append((loader_root / name).read_text(encoding="utf-8"))
    return False


def _strings(node: Any) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, dict):
        node = list(node.values())
    return [s for item in node for s in _strings(item)] if isinstance(node, list) else []


def _refuse_seller(name: str, sources: list[str], template_dir: Path) -> None:
    if _reads_seller(sources, template_dir):
        raise ParamRenderError(
            f"{name}: the template reads seller.*, which only the platform can fill in. "
            "Replace it in the template with a parameter and try again."
        )


class _Marked:
    """Turns each file a template or a parameter names into a token that remembers which of the two it was."""

    def __init__(self, template_dir: Path, specs_root: Path, name: str) -> None:
        self.named: list[tuple[Path, str]] = []  # (source, preferred path in the folder)
        marked = self

        class Own(_Files):
            def url(self, ref: str) -> str:
                return marked.token(self._locate(ref), Path(ref).as_posix())

        class Given(_ParameterFiles):
            def url(self, ref: str) -> str:
                return marked.token(self._locate(ref), Path(ref).name)

        self.own = Own(template_dir)
        self.given = Given(template_dir, specs_root, name)

    def token(self, source: Path, wanted: str) -> str:
        self.named.append((source, wanted))
        return f"{_TOKEN}{len(self.named) - 1}"

    def restore(self, node: Any) -> Any:
        """``node`` with each token back as a ``file_path``."""
        if isinstance(node, list):
            return [self.restore(item) for item in node]
        if not isinstance(node, dict):
            return node
        result = {}
        for key, value in node.items():
            if key == "external_url" and isinstance(value, str) and value.startswith(_TOKEN):
                key = "file_path"
            result[key] = self.restore(value)
        return result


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
        schema = template.parameter_schema or {}
        values = local_parameters(template, name, declared_parameters(schema, name, parameters))
        if invalid := validate_parameters(template, values):
            raise ParamRenderError(f"{name}: {'; '.join(invalid)}")
        # The folder keeps what is rendered here, so nothing may depend on who the seller is.
        # A default only counts when the param file leaves it in use.
        used_defaults = [prop.get("default") for key, prop in schema.get("properties", {}).items() if key not in values]
        bodies = [(template_dir / file).read_text(encoding="utf-8") for file in BODY_FILES.values()]
        _refuse_seller(name, bodies + _strings(used_defaults), template_dir)
        # The platform's rules, on the bodies as they are uploaded.
        shared = prepare_template(template_dir, schema)
        prepared = prepare_parameters(
            shared, template_dir, specs_root=specs_root, service_name=name, parameters=parameters
        )
        check_rendered(prepared, local_parameters(template, name, prepared.parameters))

        marked = _Marked(template_dir, specs_root, name)
        named = prepare_template(template_dir, schema, files=marked.own)
        given = prepare_parameters(
            named,
            template_dir,
            specs_root=specs_root,
            service_name=name,
            parameters=parameters,
            files=marked.given,
        )
        rendered = render_service_data(
            TemplateSpec(parameter_schema=named.parameter_schema, **cast("dict[str, Any]", named.bodies)),
            local_parameters(template, name, declared_parameters(schema, name, given.parameters)),
            synthetic_seller_context(),
        )
    except ValueError as exc:
        if isinstance(exc, ParamRenderError):
            raise
        raise ParamRenderError(f"{name}: {exc}") from exc

    def locate(ref: str) -> tuple[Path, str]:
        if ref.startswith(_TOKEN):
            return marked.named[int(ref.removeprefix(_TOKEN))]
        # A preset's override, which no rewriting reaches.
        return marked.given._locate(ref), Path(ref).name

    return {kind: marked.restore(rendered[f"{kind}_data"]) for kind in _KINDS}, locate


def _render_lenient(
    template_dir: Path, specs_root: Path, name: str, parameters: dict[str, Any]
) -> tuple[Documents, Locate]:
    """A local template without a ``parameter_schema.json``, rendered as the other ``specs`` commands do."""
    bodies = [
        (template_dir / file).read_text(encoding="utf-8")
        for file in BODY_FILES.values()
        if (template_dir / file).is_file()
    ]
    _refuse_seller(name, bodies, template_dir)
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
        # The template's own file comes before one in a folder that is already there.
        shared = "/" in ref and (specs_root.parent / "docs" / Path(ref).name).is_file()
        if not shared and not os.path.isabs(ref) and (template_dir / ref).is_file():
            return template_dir / ref, Path(ref).as_posix()
        return beside(ref)

    return documents, locate


# ---------------------------------------------------------------------------
# Referenced files
# ---------------------------------------------------------------------------


class _Copier:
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


def _has_populator(repo_root: Path) -> bool:
    for config in (repo_root / "templates" / "config.json", repo_root / "config.json"):
        try:
            if "services_populator" in json.loads(config.read_text()):
                return True
        except (OSError, ValueError, TypeError):
            continue
    return False
