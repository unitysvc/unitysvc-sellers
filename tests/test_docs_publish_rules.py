"""The publish rules ``specs validate`` misses, over the examples in ``docs/examples/``.

Each test copies an example, breaks one thing and expects one error naming it.
"""

import re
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
    """Copy an example, without the TOML labels and annotation markers, so an edit can name a bare line."""
    root = Path(shutil.copytree(EXAMPLES / recipe, tmp_path / recipe))
    for toml in root.glob("specs/*/*/*.toml"):
        text = re.sub(r" # (?:(?:required|typical|optional)(?: \(\d+\))?|\(\d+\)!)$", "", toml.read_text(), flags=re.M)
        toml.write_text(text)
    return root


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
    ("addition", "expected"),
    [
        ('meta = { channels = ["other"] }\n', ("'default'", "connectivity test")),
        ('meta = { test = { status = "skip" } }\n', ("'default'", "connectivity test")),
    ],
    ids=["names-another-channel", "skipped"],
)
def test_me_bound_channel_without_a_test(addition, expected, tmp_path):
    root = _copy("me-services-app", tmp_path)
    _edit(root, "digest/listing.toml", SCRIPT, SCRIPT + addition)
    _validate_misses_it(root)
    _only_error(root, "acme/digest", *expected)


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
    _edit(root, "web-app/listing.toml", '\ntype = "base_cost"', '\ntype = "constant"\nprice = "1"')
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


@pytest.mark.parametrize(
    ("recipe", "listing", "after"),
    [
        ("metered-gateway", "chat-api/listing.toml", '"$doc_preset" = "api_connectivity"\n'),
        ("me-services-app", "digest/listing.toml", SCRIPT),
        ("hosted-app", "web-app/listing.toml", PRESET),
    ],
)
def test_only_connectivity_test_is_inactive(recipe, listing, after, tmp_path):
    root = _copy(recipe, tmp_path)
    _edit(root, listing, after, after + "is_active = false\n")
    _validate_misses_it(root)
    _only_error(root, "active connectivity_test")


def test_skipped_connectivity_test_still_counts(tmp_path):
    root = _copy("metered-gateway", tmp_path)
    preset = '"$doc_preset" = "api_connectivity"\n'
    _edit(root, "chat-api/listing.toml", preset, preset + 'meta = { test = { status = "skip" } }\n')
    assert publish_errors(root) == []


@pytest.mark.parametrize(
    "price",
    [
        'type = "constant"\nprice = "0"',
        'type = "step"\nprice = "1"',
        'type = "one_million_tokens"\nprice = "1"',
        'type = "one_hour"\nprice = "0"',
        'type = "channel"\ndefault = "default"\nchannels = { default = { type = "constant", price = "0" } }',
    ],
    ids=["zero", "per-step", "per-token", "zero-per-hour", "channel-keyed"],
)
def test_container_price_that_earns_nothing_for_running_time(price, tmp_path):
    root = _copy("hosted-app", tmp_path)
    _edit(root, "web-app/listing.toml", '\ntype = "base_cost"', "\n" + price)
    _only_error(root, "acme/web-app", "'default'", "list_price")


@pytest.mark.parametrize(
    "price",
    [
        'type = "one_hour"\nprice = "1"',
        'type = "constant"\nprice = "1"',
        'type = "channel"\ndefault = "default"\nchannels = { default = { type = "base_cost" } }',
        'type = "add"\nprices = [{ type = "base_cost" }, { type = "constant", price = "1" }]',
        'type = "multiply"\nfactor = "1.2"\nbase = { type = "base_cost" }',
    ],
    ids=["per-hour", "constant", "channel-base-cost", "base-cost-plus-margin", "base-cost-times-margin"],
)
def test_container_price_that_may_cover_the_cost(price, tmp_path):
    root = _copy("hosted-app", tmp_path)
    _edit(root, "web-app/listing.toml", '\ntype = "base_cost"', "\n" + price)
    assert publish_errors(root) == []
    _validate_misses_it(root)  # and core accepts the price too


def test_deprecated_service_still_gets_the_channel_rules(tmp_path):
    root = _copy("metered-gateway", tmp_path)
    _edit(root, "chat-api/listing.toml", INTERFACES, "")
    _edit(root, "chat-api/listing.toml", 'status = "ready"', 'status = "deprecated"')
    _only_error(root, "acme/chat-api:", "user_access_interfaces")


@pytest.mark.parametrize(
    ("recipe", "pattern", "old", "new"),
    [
        (
            "external-listing",
            "notes-app/offering.toml",
            "[details.links]",
            "[upstream_access_config]\ndefault = 1\n[details.links]",
        ),
        ("me-services-app", "digest/listing.toml", SCRIPT, SCRIPT + 'meta = "x"\n'),
    ],
    ids=["channel", "meta"],
)
def test_malformed_value_is_an_error_not_a_crash(recipe, pattern, old, new, tmp_path):
    root = _copy(recipe, tmp_path)
    _edit(root, pattern, old, new)
    _only_error(root, "malformed")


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
