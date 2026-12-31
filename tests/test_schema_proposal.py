"""``specs propose-schema``: the one-time parameter_schema.json utility."""

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from unitysvc_sellers.cli import app
from unitysvc_sellers.schema_proposal import (
    propose_schemas,
    schema_path,
    validate_proposal,
    write_schema,
)

# Shaped like a key, but not one.
FAKE_KEY = "sk-" + "x" * 24

OFFERING = """{
  "name": "{{ service_name }}",
  "service_type": "llm",
  "description": "{{ summary }}",
  "summary": "{{ summary }}",
  "status": "ready",
  "capabilities": {{ capabilities | tojson }},
  "upstream_access_config": {"api": {"access_method": "http", "base_url": "{{ base_url }}"}}
}
"""
LISTING = """{
  "name": "{{ service_name }}",
  "display_name": "{{ title | default('Untitled') }}",
  "status": "ready",
  "currency": "USD"
}
"""
PROVIDER = """{"name": "{{ provider_name }}", "display_name": "Acme", "homepage": "https://example.com",
"contact_email": "a@example.com", "status": "ready"}
"""


def _write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data))


def _repo(root: Path, services: dict[str, dict[str, Any]], offering: str = OFFERING) -> Path:
    template = root / "templates"
    _write(template / "offering.json.j2", offering)
    _write(template / "listing.json.j2", LISTING)
    _write(template / "provider.json", PROVIDER)
    for name, parameters in services.items():
        _write(root / "specs" / f"{name}.json", {"parameters": parameters})
    return root


def _service(**extra: Any) -> dict[str, Any]:
    return {"summary": "A model", "capabilities": ["chat"], "base_url": "https://api.example.com/v1", **extra}


def _properties(root: Path) -> dict[str, Any]:
    proposals, _ = propose_schemas(root)
    return proposals[0].schema["properties"]


def _flags(root: Path) -> set[tuple[str, str]]:
    proposals, _ = propose_schemas(root)
    return {(f.kind, f.parameter) for f in proposals[0].flags}


def test_infers_from_all_param_files_and_overrides(tmp_path: Path) -> None:
    root = _repo(tmp_path, {"acme/a": _service(size=1, mixed=1), "acme/b": _service(mixed="one")})
    _write(root / "specs/acme/b.override.json", {"parameters": {"size": 2.5, "extra": True}})

    properties = _properties(root)

    assert properties["size"]["type"] == "number"
    assert properties["mixed"]["type"] == ["integer", "string"]
    assert properties["extra"] == {"default": None, "type": ["boolean", "null"]}
    assert properties["capabilities"] == {"default": ["chat"], "type": "array"}
    assert properties["service_name"]["type"] == "string"
    assert properties["provider_name"]["default"] == "acme"
    flags = _flags(root)
    assert ("ambiguous-type", "mixed") in flags
    assert ("missing-default", "extra") in flags
    assert ("optional", "extra") in flags
    assert ("unused", "size") in flags


def test_default_filter_supplies_the_default_of_an_unsent_variable(tmp_path: Path) -> None:
    root = _repo(tmp_path, {"acme/a": _service()})

    assert _properties(root)["title"] == {"default": "Untitled", "type": "string"}
    assert {("guarded", "title"), ("unsent", "title")} <= _flags(root)


def test_credentials_never_become_defaults(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        {
            "acme/a": _service(
                api_key=FAKE_KEY,
                password="hunter2",
                env_api_key_name="ACME_API_KEY",
                headers={"Authorization": "Bearer ${ secrets.ACME_API_KEY }"},
                extra={"note": FAKE_KEY},
                hook="https://user:hunter2@example.com/x",
                fallback={"api_key": "${ secrets.KEY ?? hunter2 }"},
            )
        },
    )

    proposals, _ = propose_schemas(root)
    properties = proposals[0].schema["properties"]

    text = json.dumps(proposals[0].schema) + repr(proposals[0].flags)
    assert FAKE_KEY not in text and "hunter2" not in text
    for name in ("api_key", "password", "extra", "hook", "fallback"):
        assert properties[name]["default"] is None, name
    assert properties["env_api_key_name"] == {
        "default": "ACME_API_KEY",
        "pattern": "^[A-Z_][A-Z0-9_]*$",
        "type": "string",
    }
    assert properties["headers"]["default"] == {"Authorization": "Bearer ${ secrets.ACME_API_KEY }"}
    assert {("sensitive", "api_key"), ("sensitive", "extra"), ("missing-default", "password")} <= _flags(root)


def _keyed(reference: str) -> str:
    """OFFERING with ``reference`` as the channel's api_key."""
    url = '"base_url": "{{ base_url }}"'
    return OFFERING.replace(url, f'{url}, "api_key": "{reference}"')


@pytest.mark.parametrize(
    "reference",
    [
        "${ secrets.{{ key_name }} }",
        "${secrets.{{- key_name | default('ACME_API_KEY') -}} ?? none }",
        "{{ '${ secrets.' ~ key_name ~ ' }' }}",
    ],
)
def test_a_name_used_as_the_sellers_secret_is_format_secret(tmp_path: Path, reference: str) -> None:
    root = _repo(tmp_path, {"acme/a": _service(key_name="ACME_API_KEY")}, offering=_keyed(reference))

    prop = _properties(root)["key_name"]

    assert prop == {"default": "ACME_API_KEY", "format": "secret", "type": "string"}
    assert not [kind for kind, _ in _flags(root) if kind == "secret-owner"]


def test_a_name_used_as_the_customers_secret_is_not_format_secret(tmp_path: Path) -> None:
    offering = _keyed("${ customer_secrets.{{ env_api_key_name }} }")
    root = _repo(tmp_path, {"acme/a": _service(env_api_key_name="ACME_API_KEY")}, offering=offering)

    proposals, _ = propose_schemas(root)

    assert proposals[0].schema["properties"]["env_api_key_name"] == {
        "default": "ACME_API_KEY",
        "pattern": "^[A-Z_][A-Z0-9_]*$",
        "type": "string",
    }
    assert ("secret-owner", "env_api_key_name") not in _flags(root)
    assert validate_proposal(proposals[0]) == []


@pytest.mark.parametrize(
    "reference",
    [
        "${ secrets.{{ env_api_key_name }} ?? ${ customer_secrets.{{ env_api_key_name }} }",
        "${ customer_secrets.{{ env_api_key_name }}_KEY }",
        "${ customer_secrets.{{ env_api_key_name | upper }} }",
        "{% raw %}${ customer_secrets.{{ params.env_api_key_name }} }{% endraw %}",
    ],
)
def test_unclear_ownership_is_flagged_and_not_format_secret(tmp_path: Path, reference: str) -> None:
    root = _repo(tmp_path, {"acme/a": _service(env_api_key_name="ACME_API_KEY")}, offering=_keyed(reference))

    assert "format" not in _properties(root)["env_api_key_name"]
    assert ("secret-owner", "env_api_key_name") in _flags(root)


def test_an_existing_secret_format_on_a_customer_name_is_flagged(tmp_path: Path) -> None:
    offering = _keyed("${ customer_secrets.{{ env_api_key_name }} }")
    root = _repo(tmp_path, {"acme/a": _service(env_api_key_name="ACME_API_KEY")}, offering=offering)
    reviewed = {"default": "ACME_API_KEY", "format": "secret", "type": "string"}
    _write(root / "templates/parameter_schema.json", {"properties": {"env_api_key_name": reviewed}})

    assert _properties(root)["env_api_key_name"] == reviewed
    assert ("secret-owner", "env_api_key_name") in _flags(root)


def test_a_secret_name_may_be_blank_or_unsent(tmp_path: Path) -> None:
    offering = _keyed("${ customer_secrets.{{ key_name }} }${ customer_secrets.{{ unsent_name }} }")
    root = _repo(tmp_path, {"acme/a": _service(key_name="")}, offering=offering)

    properties = _properties(root)

    assert properties["key_name"]["pattern"] == "^([A-Z_][A-Z0-9_]*)?$"
    assert properties["unsent_name"] == {"default": None, "type": ["string", "null"], "pattern": "^[A-Z_][A-Z0-9_]*$"}
    assert ("missing-default", "unsent_name") in _flags(root)


def test_one_credential_keeps_every_value_of_a_parameter_out(tmp_path: Path) -> None:
    root = _repo(
        tmp_path,
        {
            "acme/a": _service(target="json://host/opaque", auth={"Authorization": "Basic {{ params.basic }}"}),
            "acme/b": _service(target="json://user:hunter2@host", auth={"Authorization": "Basic {{ params.basic }}"}),
        },
    )

    properties = _properties(root)

    assert properties["target"]["default"] is None
    assert properties["auth"]["default"] == {"Authorization": "Basic {{ params.basic }}"}


def test_proposal_passes_the_shared_rules(tmp_path: Path) -> None:
    root = _repo(tmp_path, {"acme/a": _service(), "acme/b": _service(summary="Another")})

    proposals, _ = propose_schemas(root)

    assert validate_proposal(proposals[0]) == []
    assert not (root / "templates/parameter_schema.json").exists()


def test_validation_reports_every_body(tmp_path: Path) -> None:
    root = _repo(tmp_path, {"acme/a": _service()}, offering="{% for x in capabilities %}{% endfor %}{}")
    _write(root / "templates/listing.json.j2", '{"name": "{{ dict(a=1) }}"}')

    proposals, _ = propose_schemas(root)
    errors = "\n".join(validate_proposal(proposals[0]))

    assert "offering.json" in errors and "For is not allowed" in errors
    assert "listing.json" in errors and "methods may be called" in errors


def test_validation_messages_do_not_echo_values(tmp_path: Path) -> None:
    offering = OFFERING.replace('"status": "ready",', '"status": "{{ token }}",')
    root = _repo(tmp_path, {"acme/a": _service(token="hunter2")}, offering=offering)

    proposals, _ = propose_schemas(root)
    errors = "\n".join(validate_proposal(proposals[0]))

    assert errors and "hunter2" not in errors


def test_template_syntax_in_a_value_stays_literal_as_a_default(tmp_path: Path) -> None:
    root = _repo(tmp_path, {"acme/a": _service(summary="Send {{ message }}")})

    proposals, _ = propose_schemas(root)

    assert validate_proposal(proposals[0]) == []
    assert proposals[0].schema["properties"]["summary"]["default"] == "{% raw %}Send {{ message }}{% endraw %}"
    assert ("template-syntax", "summary") in _flags(root)


def test_rerun_keeps_reviewed_properties_and_the_file_bytes(tmp_path: Path) -> None:
    root = _repo(tmp_path, {"acme/a": _service()})
    path = schema_path(root, root / "templates")
    proposals, _ = propose_schemas(root)
    assert write_schema(proposals[0], path)
    first = path.read_bytes()

    proposals, _ = propose_schemas(root)
    assert not write_schema(proposals[0], path)
    assert path.read_bytes() == first

    reviewed = json.loads(first)
    reviewed["title"] = "Reviewed"
    reviewed["properties"]["summary"] = {"default": "Chosen", "type": "string", "title": "Summary"}
    path.write_text(json.dumps(reviewed))
    _write(root / "specs/acme/b.json", {"parameters": _service(added=3)})

    proposals, _ = propose_schemas(root)

    assert proposals[0].schema["title"] == "Reviewed"
    assert proposals[0].schema["properties"]["summary"] == reviewed["properties"]["summary"]
    assert proposals[0].schema["properties"]["added"]["type"] == ["integer", "null"]


def test_command_writes_outside_the_repository(tmp_path: Path) -> None:
    root = _repo(tmp_path / "repo", {"acme/a": _service(api_key=FAKE_KEY)})
    _write(root / "specs/acme/system.json", {"template": "hosted", "parameters": {}})
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    output = tmp_path / "out"

    result = CliRunner().invoke(app, ["specs", "propose-schema", str(root), "-o", str(output)])

    assert result.exit_code == 0, result.output
    assert (output / "templates/parameter_schema.json").is_file()
    assert {p: p.read_bytes() for p in root.rglob("*") if p.is_file()} == before
    assert "sensitive" in result.output and FAKE_KEY not in result.output
    assert "system templates" in result.output
