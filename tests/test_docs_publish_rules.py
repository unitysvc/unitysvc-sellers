"""The publish rules ``specs validate`` misses, over the examples in ``docs/examples/``.

Each test copies an example, breaks one thing and expects one error naming it.
"""

import shutil
from pathlib import Path

import pytest
from docs_tools.publish_rules import publish_errors
from typer.testing import CliRunner

from unitysvc_sellers.cli import app

EXAMPLES = Path(__file__).resolve().parents[1] / "docs" / "examples"

INTERFACES = """[user_access_interfaces.default]
access_method = "http"
base_url = "${API_GATEWAY_BASE_URL}/{{ service_name }}"
"""
SCRIPT = 'file_path = "connectivity.py"\n'
PRESET = '"$doc_preset" = "container_connectivity"\n'


def _copy(recipe: str, tmp_path: Path) -> Path:
    return Path(shutil.copytree(EXAMPLES / recipe, tmp_path / recipe))


def _edit(root: Path, pattern: str, old: str, new: str) -> None:
    (path,) = root.glob(f"specs/acme/{pattern}")
    text = path.read_text()
    assert text.count(old) == 1, f"{old!r} in {path}"
    path.write_text(text.replace(old, new))


def _only_error(root: Path, *words: str) -> None:
    errors = publish_errors(root)
    assert len(errors) == 1, errors
    for word in words:
        assert word in errors[0]


def _validate_misses_it(root: Path) -> None:
    result = CliRunner().invoke(app, ["specs", "validate", str(root)])
    assert result.exit_code == 0, result.output


@pytest.mark.parametrize("example", sorted(p.name for p in EXAMPLES.iterdir() if p.is_dir()))
def test_examples_are_publishable(example):
    assert publish_errors(EXAMPLES / example) == []


@pytest.mark.parametrize("kind", ["provider", "offering", "listing"])
@pytest.mark.parametrize("status_line", ['status = "draft"\n', ""], ids=["draft", "omitted"])
def test_draft_status(kind, status_line, tmp_path):
    root = _copy("external-listing", tmp_path)
    _edit(root, f"notes-app/{kind}.toml", 'status = "ready"\n', status_line)
    _validate_misses_it(root)
    _only_error(root, "acme/notes-app", kind, "draft")


def test_gateway_channel_without_interfaces(tmp_path):
    root = _copy("metered-gateway", tmp_path)
    _edit(root, "chat-api/listing.toml", INTERFACES, "")
    _validate_misses_it(root)
    _only_error(root, "acme/chat-api:", "'default'", "user_access_interfaces")


def test_only_inactive_channels_without_interfaces(tmp_path):
    root = _copy("metered-gateway", tmp_path)
    _edit(root, "chat-api/listing.toml", INTERFACES, "")
    _edit(root, "chat-api/offering.toml", "base_url =", "is_active = false\nbase_url =")
    _validate_misses_it(root)
    _only_error(root, "acme/chat-api:", "user_access_interfaces")


@pytest.mark.parametrize(
    "addition",
    ['meta = { channels = ["other"] }\n', 'meta = { test = { status = "skip" } }\n', "is_active = false\n"],
    ids=["names-another-channel", "skipped", "inactive"],
)
def test_me_bound_channel_without_a_test(addition, tmp_path):
    root = _copy("me-services-app", tmp_path)
    _edit(root, "digest/listing.toml", SCRIPT, SCRIPT + addition)
    _validate_misses_it(root)
    _only_error(root, "acme/digest", "'default'", "connectivity test")


def test_me_bound_channel_named_by_its_test(tmp_path):
    root = _copy("me-services-app", tmp_path)
    _edit(root, "digest/listing.toml", SCRIPT, SCRIPT + 'meta = { channels = ["default"] }\n')
    assert publish_errors(root) == []


@pytest.mark.parametrize(
    "endpoint",
    [
        'base_url = "https://example.com"\n',
        'servers = [{ name = "a", base_url = "https://example.com" }]\n',
    ],
    ids=["channel", "server"],
)
def test_me_bound_channel_with_an_endpoint_needs_interfaces(endpoint, tmp_path):
    root = _copy("me-services-app", tmp_path)
    _edit(
        root,
        "digest/offering.toml",
        "[[upstream_access_config.default.customer_access_requests]]",
        f"[upstream_access_config.default]\n{endpoint}\n[[upstream_access_config.default.customer_access_requests]]",
    )
    _validate_misses_it(root)
    _only_error(root, "acme/digest", "'default'", "user_access_interfaces")


def test_container_channel_mixed_with_another(tmp_path):
    root = _copy("hosted-app", tmp_path)
    _edit(
        root,
        "web-app/offering.toml",
        'auth = "app"\n',
        'auth = "app"\n\n[upstream_access_config.api]\nbase_url = "https://example.com"\n',
    )
    # A base_cost price would make validate refuse the mix for its own reason.
    _edit(root, "web-app/listing.toml", 'type = "base_cost"', 'type = "constant"\nprice = "1"')
    _validate_misses_it(root)
    _only_error(root, "acme/web-app", "container channel", "combined")


def test_list_price_names_a_missing_channel(tmp_path):
    root = _copy("metered-gateway", tmp_path)
    _edit(
        root,
        "chat-api/listing.toml",
        INTERFACES,
        INTERFACES + '\n[list_price]\ntype = "channel"\ndefault = "default"\n'
        'channels = { default = { type = "constant", price = "1" }, premium = { type = "constant", price = "2" } }\n',
    )
    _validate_misses_it(root)
    _only_error(root, "acme/chat-api:", "list_price", "'premium'")


def test_container_service_without_a_connectivity_test(tmp_path):
    root = _copy("hosted-app", tmp_path)
    _edit(root, "web-app/listing.toml", '[documents."Connectivity test"]\n' + PRESET, "")
    _validate_misses_it(root)
    _only_error(root, "acme/web-app", "connectivity_test")


def test_container_channel_without_a_list_price(tmp_path):
    root = _copy("hosted-app", tmp_path)
    _edit(root, "web-app/listing.toml", '[list_price]\ntype = "base_cost"\n', "")
    _validate_misses_it(root)
    _only_error(root, "acme/web-app", "'default'", "list_price")


def test_deprecated_container_service_needs_no_list_price(tmp_path):
    root = _copy("hosted-app", tmp_path)
    _edit(root, "web-app/listing.toml", '[list_price]\ntype = "base_cost"\n', "")
    _edit(root, "web-app/listing.toml", 'status = "ready"', 'status = "deprecated"')
    assert publish_errors(root) == []


def test_unreadable_file_is_an_error(tmp_path):
    root = _copy("external-listing", tmp_path)
    _edit(root, "notes-app/offering.toml", 'name = "notes-app"', "name = ")
    _only_error(root, "acme/notes-app", "offering")


def test_folder_with_only_a_param_file(tmp_path):
    """A platform member is a param file the backend renders: there is no service folder."""
    (tmp_path / "specs" / "acme").mkdir(parents=True)
    (tmp_path / "specs" / "acme" / "member.json").write_text('{"template": "llm", "parameters": {}}')
    assert publish_errors(tmp_path) == []
