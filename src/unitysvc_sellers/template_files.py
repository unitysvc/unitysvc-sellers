"""The local files a local template's services refer to.

A template on the platform holds three bodies and a parameter schema, no files.
So a ``file_path`` written in a body or in a parameter value is uploaded and
sent as the ``external_url`` of the stored copy. This is done in memory: the
files of the repository keep their local references.

``specs validate``, local rendering and ``specs upload`` share this, so what one
accepts the others do too.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path, PureWindowsPath
from typing import Any

from unitysvc_core.local_template import render_local_service
from unitysvc_core.preparation import (
    S3_PLACEHOLDER,
    Attachment,
    DiskReader,
    convert_convenience_fields_to_documents,
    resolve_file_references,
)
from unitysvc_core.template_render import FormRenderError, TemplateSpec

from .utils import dump_canonical_json, repository_root

BODY_FILES = {
    "offering_template": "offering.json.j2",
    "listing_template": "listing.json.j2",
    "provider_template": "provider.json",
}
# Template-folder files that a rendered service folder does not get, so cannot be referred to.
_NOT_REFERABLE = {"offering.json.j2", "listing.json.j2", "config.json", "parameter_schema.json", "template_id.json"}
# The documents the platform renders itself, so the only ones it takes as a Jinja template.
_PLATFORM_RENDERED = ("code_example", "connectivity_test")
_CONVENIENCE_FIELDS = ("logo", "terms_of_service")
# ``"file_path": "<literal>"`` in a body, and the Jinja comments to leave alone.
_LITERAL = re.compile(
    r"""(?P<comment>\{\#.*?\#\})"""
    r"""|(?P<q>["'])file_path(?P=q)(?P<sep>\s*:\s*)(?P<vq>["'])(?P<value>(?:\\.|(?!(?P=vq))[^\\\n])*)(?P=vq)"""
    r"""(?=\s*(?:[,}]|\{[%#]|$))""",
    re.DOTALL,
)
_HINT = (
    " (a local file can be named only as a literal 'file_path' in a template body or in a parameter value; "
    "for a logo or terms of service, declare a document with that file_path)"
)


class TemplateFileError(ValueError):
    """A template, or a local file it names, that cannot be sent to the platform."""


@dataclass
class PreparedTemplate:
    """A template and one service's parameters as they are sent."""

    parameter_schema: dict[str, Any]
    bodies: dict[str, str]
    parameters: dict[str, Any] = field(default_factory=dict)
    #: Paths needed when materializing nested template files locally.
    paths: frozenset[str] = frozenset()
    #: Object key -> file, for everything the bodies and parameters name.
    attachments: dict[str, Attachment] = field(default_factory=dict)
    #: URLs of the Jinja templates among them.
    template_urls: dict[str, str] = field(default_factory=dict)


class _Files:
    """Template-owned paths always start at the template, including Markdown assets."""

    def __init__(self, template_dir: Path) -> None:
        self.root = template_dir.resolve()
        self.attachments: dict[str, Attachment] = {}
        self.template_urls: dict[str, str] = {}
        self.urls: dict[str, str] = {}

    def _locate(self, ref: str) -> Path:
        path = PureWindowsPath(ref)
        if path.anchor or ".." in path.parts:
            raise TemplateFileError(f"Expected a relative path inside the template directory without '..': {ref}")
        if Path(ref).as_posix() in _NOT_REFERABLE:
            raise TemplateFileError(f"File not found: {ref}")
        return self.root / ref

    def url(self, ref: str) -> str:
        if ref not in self.urls:
            path = self._locate(ref)
            try:
                # As a platform-rendered document: a Jinja file is sent as written, by URL.
                resolved, files = resolve_file_references(
                    {"category": _PLATFORM_RENDERED[0], "file_path": os.path.relpath(path, self.root)},
                    DiskReader(self.root),
                )
            except ValueError as exc:
                raise TemplateFileError(f"{ref}: {exc}") from exc
            if "external_url" not in resolved:
                raise TemplateFileError(
                    f"{ref}: reads enrollment parameters, so it must be sent inline, which a template cannot do"
                )
            self.attachments.update(files)
            self.urls[ref] = resolved["external_url"]
            if path.name.endswith(".j2"):
                self.template_urls[resolved["external_url"]] = ref
        return self.urls[ref]

    def value(self, node: Any) -> Any:
        """``node`` with every ``file_path`` replaced by an ``external_url``."""
        if isinstance(node, list):
            return [self.value(item) for item in node]
        if not isinstance(node, dict):
            return node
        result: dict[str, Any] = {}
        for key, item in node.items():
            if key == "file_path" and isinstance(item, str):
                result["external_url"] = self.url(item)
            else:
                result[key] = self.value(item)
        return result

    def body(self, source: str) -> str:
        def replace(match: re.Match[str]) -> str:
            value = match["value"]
            if match["comment"] or "{{" in value or "{%" in value:
                return match[0]  # a computed path stays, and the platform's rules refuse it
            if match["vq"] == '"':
                value = json.loads(f'"{value}"')
            q, vq = match["q"], match["vq"]
            return f"{q}external_url{q}{match['sep']}{vq}{self.url(value)}{vq}"

        return _LITERAL.sub(replace, source)

    def provider(self, source: str) -> str:
        """``provider.json``, its local ``logo`` and ``terms_of_service`` written as documents."""
        try:
            data = json.loads(source)
        except ValueError:
            return self.body(source)
        local = [
            f
            for f in _CONVENIENCE_FIELDS
            if isinstance(data, dict)
            and isinstance(data.get(f), str)
            and data[f]
            and "{" not in data[f]
            and not data[f].startswith(("http://", "https://"))
        ]
        if not local:
            return self.body(source)
        moved = convert_convenience_fields_to_documents({f: data.pop(f) for f in local})
        data["documents"] = {**(data.get("documents") or {}), **moved["documents"]}
        return dump_canonical_json(self.value(data))


class _ParameterFiles(_Files):
    """Service parameters retain direct upload's repository and docs/ lookup."""

    def __init__(self, template_dir: Path, specs_root: Path, service_name: str) -> None:
        super().__init__(template_dir)
        self.template_dir = Path(os.path.abspath(template_dir))
        self.service_dir = Path(os.path.abspath(specs_root / service_name))
        self.docs_dir = Path(os.path.abspath(specs_root)).parent / "docs"
        self.root = repository_root(self.service_dir)

    def _locate(self, ref: str) -> Path:
        if "/" in ref:
            shared = self.docs_dir / Path(ref).name
            if shared.is_file():
                return shared
            if os.path.isabs(ref):
                raise TemplateFileError(f"Absolute paths are not allowed: {ref}")
            path = Path(os.path.normpath(self.service_dir / ref))
            if path.parent != self.service_dir:
                return path
            ref = path.name
        if ref in _NOT_REFERABLE:
            raise TemplateFileError(f"File not found: {ref}")
        return self.template_dir / ref


def prepare_template(
    template_dir: Path, parameter_schema: dict[str, Any], *, files: _Files | None = None
) -> PreparedTemplate:
    """Prepare shared bodies and schema defaults without any service context.

    ``files`` replaces what a named file is turned into.
    """
    files = files or _Files(template_dir)
    bodies = {}
    for key, name in BODY_FILES.items():
        path = template_dir / name
        if not path.is_file():
            raise TemplateFileError(f"{template_dir}: missing template file(s): {name}")
        source = path.read_text(encoding="utf-8")
        bodies[key] = files.provider(source) if key == "provider_template" else files.body(source)

    def defaults(node: Any) -> Any:
        if isinstance(node, list):
            return [defaults(item) for item in node]
        if isinstance(node, dict):
            return {key: files.value(item) if key == "default" else defaults(item) for key, item in node.items()}
        return node

    return PreparedTemplate(
        defaults(parameter_schema),
        bodies,
        paths=frozenset(files.urls),
        attachments=files.attachments,
        template_urls=files.template_urls,
    )


def prepare_parameters(
    template: PreparedTemplate,
    template_dir: Path,
    *,
    specs_root: Path,
    service_name: str,
    parameters: dict[str, Any],
    files: _Files | None = None,
) -> PreparedTemplate:
    """Add one service's files without mutating the shared template."""
    files = files or _ParameterFiles(template_dir, specs_root, service_name)
    values = files.value(parameters)
    return replace(
        template,
        parameters=values,
        attachments=template.attachments | files.attachments,
        template_urls=template.template_urls | files.template_urls,
    )


def store_files(
    attachments: dict[str, Attachment], key_for: Callable[[Attachment], str], keys: dict[str, str]
) -> Callable[[str], str]:
    """Store prepared bytes in dependency order and map preview URLs to the returned storage keys."""
    urls: dict[str, str] = {}

    def stored(text: str) -> str:
        for before, after in urls.items():
            text = text.replace(before, after)
        return text

    for key, attachment in attachments.items():
        # Core orders linked assets before the Markdown that refers to them.
        if key not in keys and attachment.mime_type == "text/markdown":
            attachment = replace(attachment, content=stored(attachment.content.decode()).encode())
        if key not in keys:
            keys[key] = key_for(attachment)
        actual = keys[key]
        if key != actual:
            urls[f"{S3_PLACEHOLDER}/{key}"] = f"{S3_PLACEHOLDER}/{actual}"
    return stored


def _misplaced_files(
    node: Any, files: dict[str, str], templates: dict[str, str], category: Any = None, preset: bool = False
) -> list[str]:
    """Why a file named in rendered data cannot be used where it is."""
    if isinstance(node, list):
        return [e for item in node for e in _misplaced_files(item, files, templates, category, preset)]
    if not isinstance(node, dict):
        return []
    errors = []
    category = node.get("category", category)
    url = node.get("external_url")
    if isinstance(url, str) and url in files:
        if preset:
            errors.append(f"{files[url]}: a preset cannot be given a local file")
        elif url in templates and category not in _PLATFORM_RENDERED:
            errors.append(
                f"{templates[url]}: only code examples and connectivity tests can be Jinja templates; "
                "the platform does not render this document"
            )
    for key, item in node.items():
        errors += _misplaced_files(item, files, templates, category, preset or str(key).startswith("$"))
    return errors


def add_hint(message: str) -> str:
    return message + _HINT if "cannot attach files" in message else message


def check_rendered(prepared: PreparedTemplate, parameters: dict[str, Any]) -> None:
    """Render one service as the platform would; ``parameters`` are the prepared ones it is sent with.

    Raises:
        FormRenderError: the platform would not render it.
        TemplateFileError: a local file is used where the platform cannot take it.
    """
    bodies: dict[str, Any] = prepared.bodies
    spec = TemplateSpec(parameter_schema=prepared.parameter_schema, **bodies)
    try:
        data = render_local_service(spec, parameters)
    except FormRenderError as exc:
        raise FormRenderError(add_hint(str(exc))) from exc
    files = {f"{S3_PLACEHOLDER}/{key}": a.file_name for key, a in prepared.attachments.items()}
    if errors := _misplaced_files(data, files, prepared.template_urls):
        raise TemplateFileError("; ".join(dict.fromkeys(errors)))
