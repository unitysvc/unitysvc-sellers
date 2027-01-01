"""Seller templates: publish local ones and resolve references (unitysvc#3379).

A local template (``templates/<name>/``) is uploaded as it is written, and each
service is then created from its id and parameters, so the platform keeps the
parameters. Local files the template or the parameters name are uploaded and
sent by URL (:mod:`unitysvc_sellers.template_files`).

A param file whose ``template`` is no local folder names a template on the
platform: a system template by name or id, or another account's as
``<account>/<name>`` (the newest version) or ``<account>/<name>:<template_id>``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import UUID

from .exceptions import NotFoundError
from .utils import dump_canonical_json

if TYPE_CHECKING:
    from .client import Client

PARAMETER_SCHEMA_FILE = "parameter_schema.json"
TEMPLATE_ID_FILE = "template_id.json"
# The name of the template kept in ``templates/`` itself, unless its template_id.json names it.
ROOT_TEMPLATE_NAME = "default"
_PAGE = 500


class TemplateError(ValueError):
    """A local template that cannot be uploaded, or a reference that resolves to nothing."""


def _read_json_object(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise TemplateError(f"{path}: not valid JSON ({exc})") from exc
    if not isinstance(data, dict):
        raise TemplateError(f"{path}: must be a JSON object")
    return data


def read_parameter_schema(template_dir: Path) -> dict[str, Any]:
    path = template_dir / PARAMETER_SCHEMA_FILE
    if not path.is_file():
        raise TemplateError(
            f"{template_dir}: missing {PARAMETER_SCHEMA_FILE}. Declare every parameter the template takes, "
            "each with a default."
        )
    schema = _read_json_object(path)
    if not schema:
        return schema
    properties = schema.get("properties")
    if not isinstance(properties, dict):
        raise TemplateError(f"{path}: must have a 'properties' object")
    missing = sorted(k for k, v in properties.items() if not isinstance(v, dict) or "default" not in v)
    if missing:
        raise TemplateError(f"{path}: every parameter needs a 'default'; missing for {', '.join(missing)}")
    return schema


def declared_parameters(schema: dict[str, Any] | None, service_name: str, parameters: dict[str, Any]) -> dict[str, Any]:
    """``parameters`` with the path-derived values the schema declares; values written in the file win."""
    declared = (schema or {}).get("properties") or {}
    derived = {"name": service_name, "service_name": service_name, "provider_name": service_name.split("/")[0]}
    return {**{k: v for k, v in derived.items() if k in declared}, **parameters}


@dataclass
class PublishedTemplate:
    """A template on the platform, as this run uses it."""

    id: str
    #: None when the reference was not looked up in detail.
    parameter_schema: dict[str, Any] | None = None


def _plain(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    return value.to_dict() if hasattr(value, "to_dict") else {}


def list_templates(client: Client, **filters: Any) -> list[dict[str, Any]]:
    """Every template the listing returns, across pages."""
    items: list[dict[str, Any]] = []
    while True:
        response = client.templates.list(skip=len(items), limit=_PAGE, **filters)
        data = _plain(response).get("data") if _plain(response) else getattr(response, "data", None)
        page = [_plain(item) for item in (data or [])]
        items.extend(page)
        if len(page) < _PAGE:
            return items


def _is_uuid(value: str) -> bool:
    try:
        UUID(value)
    except ValueError:
        return False
    return True


def is_pinned(reference: str) -> bool:
    """Whether a reference names one version: an id, or ``<account>/<name>:<template_id>``."""
    return ":" in reference if "/" in reference else _is_uuid(reference)


class TemplateResolver:
    """Publishes and resolves the templates of one run, each once."""

    def __init__(self, client: Client, *, authoritative: bool = True) -> None:
        self._client = client
        # Only production writes over an id a template_id.json already holds.
        self._authoritative = authoritative
        self._local: dict[Path, PublishedTemplate | Exception] = {}
        self._bodies: dict[Path, dict[str, str]] = {}
        self._references: dict[str, PublishedTemplate] = {}
        self._listed: list[dict[str, Any]] | None = None
        #: ``(name, version)`` of the versions this run created.
        self.created: list[tuple[str, str]] = []

    def publish(
        self, template_dir: Path, schema: dict[str, Any], bodies: dict[str, str], *, is_root: bool = False
    ) -> PublishedTemplate:
        """Upload a local template once per run and record its id beside it."""
        key = template_dir.resolve()
        if self._bodies.setdefault(key, bodies) != bodies:
            raise TemplateError(
                f"{template_dir}: a file_path names different files for different services; "
                "use a file of the template folder, or a parameter"
            )
        if key not in self._local:
            try:
                self._local[key] = self._publish(template_dir, schema, bodies, is_root)
            except Exception as exc:
                self._local[key] = exc  # every service of the template fails with it
        result = self._local[key]
        if isinstance(result, Exception):
            raise result
        return result

    def _publish(
        self, template_dir: Path, schema: dict[str, Any], bodies: dict[str, Any], is_root: bool
    ) -> PublishedTemplate:
        sidecar = template_dir / TEMPLATE_ID_FILE
        identity = _read_json_object(sidecar) if sidecar.is_file() else {}
        name = str(identity.get("name") or ROOT_TEMPLATE_NAME) if is_root else template_dir.name
        recorded = identity.get("id")
        response = self._client.templates.upload(
            name=name,
            parameter_schema=schema,
            template_id=str(recorded) if recorded else None,
            **bodies,
        )
        template_id = str(response.template_id)
        if response.created:
            self.created.append((name, str(response.version)))
        record = {"id": template_id, "name": name}
        if (self._authoritative or not recorded) and identity != record:
            sidecar.write_text(dump_canonical_json(record), encoding="utf-8")
        return PublishedTemplate(template_id, schema)

    def resolve(self, reference: str) -> PublishedTemplate:
        """The platform template a param file names."""
        if reference not in self._references:
            self._references[reference] = (
                self._resolve_qualified(reference) if "/" in reference else self._resolve_bare(reference)
            )
        return self._references[reference]

    def _resolve_qualified(self, reference: str) -> PublishedTemplate:
        try:
            detail = _plain(self._client.templates.get(reference))
        except NotFoundError as exc:
            raise TemplateError(f"Template {reference!r} was not found, or is not offered.") from exc
        return PublishedTemplate(str(detail["id"]), detail.get("parameter_schema"))

    def _resolve_bare(self, reference: str) -> PublishedTemplate:
        """A system (or member) template by exact name, or an id or the start of one."""
        if self._listed is None:
            self._listed = list_templates(self._client)
        named = [item for item in self._listed if item.get("name") == reference]
        # A platform template keeps its bare name; then another account's (a member template); then one's own.
        for group in (
            [i for i in named if not i.get("account_name")],
            [i for i in named if i.get("account_name") and not i.get("owned")],
            named,
        ):
            if len(group) == 1:
                return PublishedTemplate(str(group[0]["id"]))
            if group:
                raise TemplateError(
                    f"Template name {reference!r} is ambiguous; use <account>/{reference} or the template id."
                )
        matches = [item for item in self._listed if str(item.get("id", "")).startswith(reference)]
        if len(matches) == 1:
            return PublishedTemplate(str(matches[0]["id"]))
        if matches:
            raise TemplateError(f"Template id prefix {reference!r} is ambiguous; use the full template id.")
        if _is_uuid(reference):
            return PublishedTemplate(reference)  # an older version, or another account's: the server decides
        raise TemplateError(f"Template {reference!r} was not found. Run `usvc seller templates list`.")


def older_version_services(client: Client, created: list[tuple[str, str]], in_run: set[str]) -> dict[str, list[str]]:
    """``{template name: services}`` of the seller's services outside this run that are on an older version.

    A service only says ``"<template name> <version>"``, so the versions are matched against the seller's own.
    """
    owned = list_templates(client, owned=True)
    older: dict[str, str] = {}
    for name, version in created:
        for item in owned:
            if item.get("name") == name and str(item.get("version")) != version:
                older[f"{name} {item.get('version')}"] = name
    found: dict[str, list[str]] = {}
    if older:
        for service in client.services.iter_all(limit=200):
            label = getattr(service, "managed_by_template", None)
            service_name = str(getattr(service, "name", ""))
            if isinstance(label, str) and label in older and service_name not in in_run:
                found.setdefault(older[label], []).append(service_name)
    return {name: sorted(set(names)) for name, names in found.items()}
