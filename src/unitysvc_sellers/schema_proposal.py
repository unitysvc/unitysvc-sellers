"""One-time proposal of ``parameter_schema.json`` for local templates.

A migration aid, not part of upload: a template's schema is committed and
reviewed, never inferred from whichever services happen to be uploaded.

For every local template the proposal is built from all of its param files,
with their ``.override.json`` companions merged, plus the variables the bodies
read. The result is a starting point; :class:`Flag` entries say what a person
has to decide.

Path-derived names
    A param file ``specs/<provider>/<name>.json`` provides ``name`` and
    ``service_name`` (``<provider>/<name>``) and ``provider_name``
    (``<provider>``). They enter the render context only when the schema
    declares them, and a value in the param file wins. A proposal therefore
    declares the ones the template reads.

Secret names
    A parameter may hold the *name* of a secret. ``format: secret`` means a
    secret of the seller's: the platform looks the name up among them and can
    refuse the service. So it is proposed only when the bodies use the
    parameter as ``${ secrets.<value> }``. A ``${ customer_secrets.<value> }``
    name gets a ``pattern`` instead. Both uses, or neither, are flagged.

Safe to rerun
    A property already in an existing ``parameter_schema.json`` is kept as
    written; only new names are added and nothing is removed.

Credentials
    A value that looks like a credential, or a literal value of a parameter
    whose name says it holds one, never becomes a default. Messages name
    parameters and services, never values.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import jinja2
import jinja2.nodes
import typer
from rich.console import Console
from unitysvc_core.local_template import (
    PARAMETER_SCHEMA_FILE,
    path_derived_parameters,
    validate_local_template,
)
from unitysvc_core.template_render import (
    RESERVED_CONTEXT_KEYS,
    SECRET_NAME_PATTERN,
    FormRenderError,
    check_template_body,
)

from .params_render import (
    _resolve_template_dir_or_none,
    discover_param_files,
    load_param_data,
    service_name_for_param,
)
from .utils import dump_canonical_json, is_hidden_path

BODY_FILES = ("provider.json", "offering.json.j2", "listing.json.j2")
_TEMPLATE_ROOTS = ("templates", "services/templates")
_NO_VALUE = object()

# Flag kinds, in the order reports list them.
FLAG_KINDS: dict[str, str] = {
    "sensitive": "sensitive: check what the parameter holds",
    "secret-owner": "secret name: check whose secret it is, and so whether it is format: secret",
    "missing-default": "missing default: null was proposed, set a real value",
    "ambiguous-type": "ambiguous type",
    "template-syntax": "value holds template syntax; the default is wrapped in {% raw %} so it stays literal",
    "sample-default": "values differ between services; the default applies only when the value is omitted",
    "optional": "sent by only some services; check the default matches what omitting it did",
    "guarded": "tested with `is defined` / `| default`, which a declared parameter changes",
    "unused": "sent but never read",
    "unsent": "read by the template but sent by no param file",
    "reserved": "reserved name the renderer provides; remove it from the param files",
    "invalid-input": "could not be read",
}

_SENSITIVE_NAME = re.compile(
    r"(api[_-]?key|access[_-]?key|private[_-]?key|secret|passw(or)?d|credential|authorization"
    r"|bearer|(^|[_-])token($|[_-])|webhook|apprise_url)",
    re.IGNORECASE,
)
_CREDENTIAL_VALUE = re.compile(
    r"(sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
    r"|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}|xox[abprs]-[A-Za-z0-9-]{10,}|hf_[A-Za-z0-9]{20,}"
    r"|svcpass_[A-Za-z0-9_-]{8,}|eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----|(?i:bearer|basic)\s+[A-Za-z0-9._~+/=-]{16,}"
    r"|[a-z][a-z0-9+.-]*://[^/\s:@$]+:[^/\s@$]+@)"
)
# ``${ secrets.X }``, or a ``{{ params.x }}`` the gateway fills per enrollment.
_SECRET_REFERENCE = re.compile(r"\$\{[^{}]*\}|\{\{\s*params\.\w+\s*\}\}")
_REFERENCE_SYNTAX = re.compile(r"[a-z][a-z0-9+.-]*://|\b(?:Bearer|Basic|Token)\b|[\s/:@?&=]")
_SECRET_NAME = re.compile(SECRET_NAME_PATTERN)
# The template text before and after the ``{{ x }}`` of ``${ secrets.{{ x }} }``.
_REFERENCE_HEAD = re.compile(r"\$\{\s*(secrets|customer_secrets)\.\s*$")
_REFERENCE_TAIL = re.compile(r"\s*(\}|\?\?)")


@dataclass(frozen=True, order=True)
class Flag:
    kind: str
    parameter: str
    detail: str = ""


@dataclass
class Proposal:
    template_dir: Path
    schema: dict[str, Any]
    services: dict[str, tuple[str, dict[str, Any]]]
    flags: list[Flag] = field(default_factory=list)


@dataclass
class _Usage:
    """How the template bodies read their variables."""

    read: set[str] = field(default_factory=set)
    guarded: set[str] = field(default_factory=set)
    # Literal fallbacks of ``name | default(<literal>)``.
    fallbacks: dict[str, list[Any]] = field(default_factory=dict)
    # Namespaces (``secrets``, ``customer_secrets``) a variable names a secret in.
    secret_owners: dict[str, set[str]] = field(default_factory=dict)


def find_templates(root: Path) -> list[Path]:
    """Local template directories under ``root``."""
    found: set[Path] = set()
    for base in (root / name for name in _TEMPLATE_ROOTS):
        if base.is_dir():
            for body in base.rglob("offering.json.j2"):
                if not is_hidden_path(body, root):
                    found.add(body.parent)
    return sorted(found)


def _template_sources(template_dir: Path) -> Iterator[str]:
    """The bodies and whatever they ``include`` from the template directory."""
    queue = [template_dir / name for name in BODY_FILES]
    seen: set[Path] = set()
    env = jinja2.Environment()
    while queue:
        path = queue.pop(0)
        if path in seen or not path.is_file():
            continue
        seen.add(path)
        source = path.read_text(encoding="utf-8")
        yield source
        try:
            tree = env.parse(source)
        except jinja2.TemplateSyntaxError:
            continue
        for include in tree.find_all(jinja2.nodes.Include):
            if isinstance(include.template, jinja2.nodes.Const):
                queue.append(template_dir / str(include.template.value))


def _literal_text(node: jinja2.nodes.Node) -> str | None:
    if isinstance(node, jinja2.nodes.TemplateData):
        return node.data
    if isinstance(node, jinja2.nodes.Const) and isinstance(node.value, str):
        return node.value
    return None


def _secret_references(tree: jinja2.nodes.Template) -> Iterator[tuple[str, str]]:
    """``(variable, namespace)`` for each ``${ <namespace>.<variable> }`` written.

    Covers ``{{ x }}`` inside the text and ``"..." ~ x ~ "..."``. Only the
    whole secret name counts: ``${ secrets.{{ x }}_KEY }`` does not.
    """
    for node in tree.find_all((jinja2.nodes.Output, jinja2.nodes.Concat)):
        assert isinstance(node, jinja2.nodes.Output | jinja2.nodes.Concat)
        before, name, namespace, after = "", "", "", ""
        for part in [*node.nodes, None]:
            text = None if part is None else _literal_text(part)
            if text is not None:
                if name:
                    after += text
                else:
                    before += text
                continue
            if name and _REFERENCE_TAIL.match(after):
                yield name, namespace
            head = _REFERENCE_HEAD.search(after if name else before)
            while isinstance(part, jinja2.nodes.Filter) and part.name in ("default", "d"):
                part = part.node
            if head and isinstance(part, jinja2.nodes.Name):
                name, namespace = part.name, head.group(1)
            else:
                name, namespace = "", ""
            before, after = "", ""


def _template_usage(template_dir: Path) -> _Usage:
    usage = _Usage()
    env = jinja2.Environment()
    loaded: set[str] = set()
    assigned: set[str] = set()
    for source in _template_sources(template_dir):
        try:
            tree = env.parse(source)
        except jinja2.TemplateSyntaxError:
            continue
        for name in tree.find_all(jinja2.nodes.Name):
            (loaded if name.ctx == "load" else assigned).add(name.name)
        assigned.update(macro.name for macro in tree.find_all(jinja2.nodes.Macro))
        for test in tree.find_all(jinja2.nodes.Test):
            if test.name in ("defined", "undefined") and isinstance(test.node, jinja2.nodes.Name):
                usage.guarded.add(test.node.name)
        for node in tree.find_all(jinja2.nodes.Filter):
            if node.name not in ("default", "d") or not isinstance(node.node, jinja2.nodes.Name):
                continue
            usage.guarded.add(node.node.name)
            try:
                fallback = node.args[0].as_const() if node.args else ""
            except jinja2.nodes.Impossible:
                fallback = _NO_VALUE
            usage.fallbacks.setdefault(node.node.name, []).append(fallback)
        for variable, namespace in _secret_references(tree):
            usage.secret_owners.setdefault(variable, set()).add(namespace)
    usage.read = loaded - assigned - set(env.globals) - {"loop", "caller", "varargs", "kwargs"}
    usage.guarded &= usage.read
    return usage


def _is_templated(value: str) -> bool:
    return "{{" in value or "{%" in value


def _is_secret_name(value: Any) -> bool:
    return value == "" or (isinstance(value, str) and bool(_SECRET_NAME.match(value)))


def _holds_credential(value: Any, key: str = "") -> bool:
    """True if ``value``, anywhere inside, may be a credential."""
    if isinstance(value, Mapping):
        return any(_holds_credential(v, str(k)) for k, v in value.items())
    if isinstance(value, list):
        return any(_holds_credential(v, key) for v in value)
    if not isinstance(value, str) or not value:
        return False
    if _CREDENTIAL_VALUE.search(value):
        return True
    if not _SENSITIVE_NAME.search(key):
        return False
    # Secret names and ``${ secrets.X }`` references are not credentials.
    return not (_is_secret_name(value) or _is_reference(value))


def _is_reference(value: str) -> bool:
    """True if ``value`` is only secret references and the syntax around them."""
    references = _SECRET_REFERENCE.findall(value)
    if not references or any("??" in reference for reference in references):
        return False
    return not _REFERENCE_SYNTAX.sub("", _SECRET_REFERENCE.sub("", value))


def _json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    return "array" if isinstance(value, list) else "object"


def _types(values: Iterable[Any]) -> list[str]:
    types = {_json_type(v) for v in values}
    if "number" in types:
        types.discard("integer")
    return sorted(types, key=lambda t: (t == "null", t))


def _same(values: list[Any]) -> bool:
    return len({json.dumps(v, sort_keys=True) for v in values}) == 1


def _propose_property(
    name: str,
    values: dict[str, Any],
    total: int,
    usage: _Usage,
    representative: str | None,
) -> dict[str, Any]:
    """A property for ``name``; ``values`` maps service name to the value sent."""
    observed = list(values.values())
    types = _types(observed)
    fallbacks = usage.fallbacks.get(name, [])
    fallback = fallbacks[0] if fallbacks and all(f is not _NO_VALUE for f in fallbacks) and _same(fallbacks) else None
    everywhere = total > 0 and len(values) == total

    owners = usage.secret_owners.get(name, set())
    holds_names = _holds_secret_names(name, observed, owners)
    if holds_names and owners == {"secrets"}:
        default = observed[0] if everywhere and _same(observed) else ""
        return {"type": "string", "format": "secret", "default": default}

    if everywhere:
        default = values[representative] if representative in values else observed[0]
    else:
        default = fallback
    # One credential-like value makes every value of the parameter suspect.
    if _holds_credential(default, name) or any(_holds_credential(v, name) for v in observed):
        default = None

    if default is not None:
        types = _types([*observed, default])
    elif types:
        types = _types([*observed, None])
    if isinstance(default, str) and _is_templated(default):
        # A string default is itself rendered; keep this one as written.
        default = None if "endraw" in default else "{% raw %}" + default + "{% endraw %}"
    prop: dict[str, Any] = {"default": default}
    if types and types != ["null"]:
        prop["type"] = types[0] if len(types) == 1 else types
    elif holds_names:
        prop["type"] = ["string", "null"] if default is None else "string"
    if holds_names:
        # Blank stands for "no key", as it does for a secret-typed parameter.
        blank = "" in observed or default == ""
        prop["pattern"] = f"^({SECRET_NAME_PATTERN[1:-1]})?$" if blank else SECRET_NAME_PATTERN
    return prop


def _holds_secret_names(name: str, observed: list[Any], owners: set[str]) -> bool:
    """True if the parameter is meant to hold the name of a secret."""
    if not owners and not (observed and _SENSITIVE_NAME.search(name)):
        return False
    return all(_is_secret_name(v) and not _holds_credential(v, name) for v in observed)


def _secret_owner_note(name: str, prop: Mapping[str, Any], observed: list[Any], usage: _Usage) -> str:
    """Why a person has to look at ``format: secret``, or "" if usage settles it."""
    owners = usage.secret_owners.get(name, set())
    formatted = prop.get("format") == "secret"
    if len(owners) > 1:
        return "used as both ${ secrets.* } and ${ customer_secrets.* }"
    if owners == {"customer_secrets"} and formatted:
        return "names the customer's secret, but format: secret is looked up among yours; remove it"
    if owners == {"secrets"} and not formatted:
        return "names your secret, but is not format: secret"
    if not owners and (formatted or _holds_secret_names(name, observed, owners)):
        return "no ${ secrets.* } or ${ customer_secrets.* } in the template uses it directly"
    return ""


def _flags_for(
    name: str,
    prop: Mapping[str, Any],
    values: dict[str, Any],
    total: int,
    usage: _Usage,
) -> Iterator[Flag]:
    """Review notes, derived from the property and the data so reruns agree."""
    observed = list(values.values())
    default = prop.get("default")
    if _SENSITIVE_NAME.search(name):
        held = "secret names" if observed and all(_is_secret_name(v) for v in observed) else "not only secret names"
        yield Flag("sensitive", name, held if observed else "no values")
    elif any(_holds_credential(v, name) for v in observed):
        yield Flag("sensitive", name, "a value looks like a credential")
    if _holds_credential(default, name):
        yield Flag("sensitive", name, "the existing default looks like a credential")
    if note := _secret_owner_note(name, prop, observed, usage):
        yield Flag("secret-owner", name, note)
    if "default" not in prop or default is None:
        yield Flag("missing-default", name)
    if any(isinstance(v, str) and _is_templated(v) for v in observed):
        yield Flag("template-syntax", name)
    kinds = [t for t in _types(observed) if t != "null"]
    if len(kinds) > 1:
        yield Flag("ambiguous-type", name, "/".join(kinds))
    elif values and not kinds:
        yield Flag("ambiguous-type", name, "only null values")
    elif not values and "type" not in prop:
        yield Flag("ambiguous-type", name, "no values to infer from")
    if len(values) > 1 and not _same(observed):
        yield Flag("sample-default", name)
    if values and len(values) < total:
        yield Flag("optional", name, f"{len(values)} of {total}")
    if name in usage.guarded:
        yield Flag("guarded", name)
    if values and name not in usage.read:
        yield Flag("unused", name)
    if not values and name in usage.read:
        yield Flag("unsent", name)


def _existing_schema(paths: Iterable[Path]) -> dict[str, Any]:
    for path in paths:
        if not path.is_file():
            continue
        try:
            schema = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as e:
            raise FormRenderError(f"{path}: not valid JSON, fix or remove it — {e}") from e
        if not isinstance(schema, dict) or not isinstance(schema.get("properties", {}), dict):
            raise FormRenderError(f"{path}: not a JSON Schema object, fix or remove it")
        return schema
    return {}


def propose_schema(
    template_dir: Path,
    param_files: Iterable[Path],
    *,
    existing: Iterable[Path] | None = None,
) -> Proposal:
    """Propose a schema for ``template_dir`` from the param files that use it.

    The first of ``existing`` (default: the template's own schema file) that is
    a file is the schema to extend.
    """
    usage = _template_usage(template_dir)
    schema = _existing_schema(existing if existing is not None else [template_dir / PARAMETER_SCHEMA_FILE])
    flags: list[Flag] = []
    services: dict[str, tuple[str, dict[str, Any]]] = {}
    for param_file in sorted(param_files):
        service_name = service_name_for_param(param_file)
        try:
            data = load_param_data(param_file)
        except ValueError as e:
            # ParamRenderError or a JSON error; neither message quotes values.
            flags.append(Flag("invalid-input", service_name, type(e).__name__))
            continue
        parameters = data.get("parameters")
        if not isinstance(parameters, dict):
            flags.append(Flag("invalid-input", service_name, "parameters is not an object"))
            continue
        services[service_name] = (service_name, parameters)

    sent: dict[str, dict[str, Any]] = {}
    for service_name, (_, parameters) in sorted(services.items()):
        for name, value in parameters.items():
            sent.setdefault(name, {})[service_name] = value
    # Defaults that differ between services all come from one of them (the one
    # that sends the most), so that they are consistent with each other.
    representative = min(services, key=lambda s: (-len(services[s][1]), s), default=None)

    properties: dict[str, Any] = dict(schema.get("properties", {}))
    for name in sorted(set(sent) | usage.read | set(properties)):
        if name in RESERVED_CONTEXT_KEYS:
            if name in sent:
                flags.append(Flag("reserved", name))
            continue
        values = sent.get(name, {})
        derived = {s: path_derived_parameters(s).get(name) for s in services}
        if representative is not None and derived[representative] is not None:
            if name in usage.read and name not in properties:
                properties[name] = {"type": "string", "default": values.get(representative, derived[representative])}
            if name in properties:
                continue
        if name not in properties:
            properties[name] = _propose_property(name, values, len(services), usage, representative)
        elif not values and name not in usage.read:
            flags.append(Flag("unused", name, "declared, but neither sent nor read"))
            continue
        flags.extend(_flags_for(name, properties[name], values, len(services), usage))

    schema = {**schema, "type": schema.get("type", "object"), "properties": properties}
    return Proposal(template_dir=template_dir, schema=schema, services=services, flags=sorted(flags))


def propose_schemas(root: Path, *, output_dir: Path | None = None) -> tuple[list[Proposal], list[Path]]:
    """Propose a schema for every local template under ``root``.

    Returns the proposals and the param files that name no local template
    (system templates, whose schema lives on the platform). Nothing is written.
    """
    groups: dict[Path, list[Path]] = {template_dir: [] for template_dir in find_templates(root)}
    others: list[Path] = []
    for param_file in discover_param_files(root):
        try:
            template = load_param_data(param_file).get("template")
        except ValueError:
            template = json.loads(param_file.read_text(encoding="utf-8")).get("template")
        template_dir = _resolve_template_dir_or_none(param_file, template)
        if template_dir is None:
            others.append(param_file)
        else:
            groups.setdefault(template_dir, []).append(param_file)

    proposals = []
    for template_dir, param_files in sorted(groups.items()):
        existing = [template_dir / PARAMETER_SCHEMA_FILE]
        if output_dir is not None:
            existing.insert(0, schema_path(root, template_dir, output_dir))
        proposals.append(propose_schema(template_dir, param_files, existing=existing))
    return proposals, others


def schema_path(root: Path, template_dir: Path, output_dir: Path | None = None) -> Path:
    """Where the proposal for ``template_dir`` is written."""
    if output_dir is None:
        return template_dir / PARAMETER_SCHEMA_FILE
    return output_dir / template_dir.relative_to(root) / PARAMETER_SCHEMA_FILE


def write_schema(proposal: Proposal, path: Path) -> bool:
    """Write the proposed schema; return False if the file already holds it."""
    if path.is_file() and json.loads(path.read_text(encoding="utf-8")) == proposal.schema:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_canonical_json(proposal.schema), encoding="utf-8")
    return True


def validate_proposal(proposal: Proposal) -> list[str]:
    """What the shared rules still refuse with the proposed schema in place.

    Works on a temporary copy, so the template directory is not touched.
    Every body is checked against the template language, because rendering
    stops at the first body that fails.
    """
    with tempfile.TemporaryDirectory(prefix="usvc-schema-") as tmp:
        for name in BODY_FILES:
            source = proposal.template_dir / name
            if source.is_file():
                shutil.copyfile(source, Path(tmp) / name)
        (Path(tmp) / PARAMETER_SCHEMA_FILE).write_text(dump_canonical_json(proposal.schema), encoding="utf-8")
        language: list[str] = []
        for name in BODY_FILES:
            path = Path(tmp) / name
            if path.is_file():
                try:
                    check_template_body(path.read_text(encoding="utf-8"), what=name.removesuffix(".j2"))
                except FormRenderError as exc:
                    language.append(str(exc))
        errors = validate_local_template(Path(tmp), proposal.services)
    # The full render reports the same language problem under another label.
    errors = [e for e in errors if not (language and "in templates (in " in e)]
    return [_redact(e, proposal) for e in language + errors]


def _redact(message: str, proposal: Proposal) -> str:
    """Drop the values validators quote back, which may be credentials."""
    message = re.sub(r"input_value=.*?, input_type", "input_type", message, flags=re.DOTALL)
    for _, parameters in proposal.services.values():
        for name, value in parameters.items():
            if isinstance(value, str) and value and _SENSITIVE_NAME.search(name) and not _is_secret_name(value):
                message = message.replace(value, "<redacted>")
    return _CREDENTIAL_VALUE.sub("<redacted>", message)


def propose_schema_command(
    data_dir: Path | None = typer.Argument(None, help="Repository root (default: current directory)"),
    output_dir: Path | None = typer.Option(
        None,
        "--output-dir",
        "-o",
        help="Write the proposals under this directory, mirroring the template paths, and leave the repository alone",
    ),
    dry_run: bool = typer.Option(False, "--dry-run", help="Report only; write nothing"),
) -> None:
    """Propose parameter_schema.json for local templates, for review (one-time migration).

    Reads every param file and override of each template. A property already in
    a schema file is kept, so reruns are safe. Parameters that need a decision
    are listed, followed by what the shared template rules would still refuse.

    A param file's path provides ``name`` and ``service_name``
    (``<provider>/<name>``) and ``provider_name``; they reach the template only
    when the schema declares them.
    """
    console = Console()

    def say(text: str) -> None:
        console.print(text, markup=False, highlight=False, soft_wrap=True)

    root = (data_dir or Path.cwd()).resolve()
    output = output_dir.resolve() if output_dir is not None else None
    try:
        proposals, others = propose_schemas(root, output_dir=output)
    except FormRenderError as exc:
        say(f"✗ {exc}")
        raise typer.Exit(1)
    if not proposals:
        say(f"No local templates found under {root}")
        raise typer.Exit(1)

    for proposal in proposals:
        relative = proposal.template_dir.relative_to(root)
        say(f"\n{relative}: {len(proposal.services)} param set(s)")
        path = schema_path(root, proposal.template_dir, output)
        if not dry_run:
            say(f"  {'wrote' if write_schema(proposal, path) else 'unchanged'}: {path}")
        for line in format_flags(proposal.flags):
            say(f"  review - {line}")
        errors = validate_proposal(proposal)
        for error in errors:
            say(f"  fails - {error}")
        if not errors:
            say("  passes the shared template rules")
    if others:
        say(f"\n{len(others)} param file(s) name no local template (system templates); skipped")


def format_flags(flags: Iterable[Flag]) -> list[str]:
    """One line per flag kind, listing the parameters."""
    by_kind: dict[str, list[str]] = {}
    for flag in flags:
        by_kind.setdefault(flag.kind, []).append(f"{flag.parameter} ({flag.detail})" if flag.detail else flag.parameter)
    return [f"{text}: {', '.join(by_kind[kind])}" for kind, text in FLAG_KINDS.items() if kind in by_kind]
