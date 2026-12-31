"""The SDK's payloads, prepared by ``unitysvc_core.preparation``, match the ones it built before."""

import json
import shutil
from pathlib import Path

import pytest
from unitysvc_core.preparation import SpecReferenceError

from unitysvc_sellers.pooled_services import build_pooled_service_payload
from unitysvc_sellers.storage import ContentHasher
from unitysvc_sellers.upload import _build_service_payload
from unitysvc_sellers.utils import repository_root

FIXTURES = Path(__file__).parent / "fixtures" / "preparation"
# Recorded from the upload path of unitysvc-sellers 0.3.34.
EXPECTED = json.loads((FIXTURES / "expected.json").read_text())


@pytest.mark.parametrize("listing", ["specs/acme/alpha/listing.json", "specs/acme/beta/listing.toml"])
def test_service_payload_matches(listing):
    provider, offering, listing_data, _ = _build_service_payload(FIXTURES / "catalog" / listing, client=ContentHasher())

    assert {"provider": provider, "offering": offering, "listing": listing_data} == EXPECTED[str(Path(listing).parent)]


def test_pooled_service_payload_matches():
    payload = build_pooled_service_payload(FIXTURES / "catalog/pooled-services/acme/pool", client=ContentHasher())

    expected = EXPECTED["pooled-services/acme/pool"]
    assert payload["service_data"] == {f"{kind}_data": expected[kind] for kind in expected}
    assert payload["member_template"] == EXPECTED["member_template"]


@pytest.fixture
def catalog(tmp_path: Path) -> Path:
    """A copy of the fixture catalog in a Git repository, with a secret beside it."""
    (tmp_path / "secret.txt").write_text("secret")
    repo = tmp_path / "repo"
    shutil.copytree(FIXTURES / "catalog", repo)
    (repo / ".git").mkdir()
    return repo


def test_a_service_cannot_reference_a_file_outside_its_repository(catalog):
    (catalog / "specs/acme/alpha/data.txt").unlink()
    (catalog / "specs/acme/alpha/data.txt").symlink_to(catalog.parent / "secret.txt")

    with pytest.raises(SpecReferenceError):
        _build_service_payload(catalog / "specs/acme/alpha/listing.json", client=ContentHasher())


@pytest.mark.parametrize("body", ["../../../../../secret.txt", "{secret}"])
def test_a_member_template_cannot_reference_a_file_outside_its_repository(catalog, body):
    folder = catalog / "pooled-services/acme/pool"
    body = body.format(secret=catalog.parent / "secret.txt")
    (folder / "member-template/template.json").write_text(json.dumps({"listing_template_file": body}))

    with pytest.raises(ValueError, match="not allowed|outside the root"):
        build_pooled_service_payload(folder, client=ContentHasher())


@pytest.mark.parametrize(
    "layout, root",
    [
        ("specs/p/s", "."),
        ("services/specs/p/s", "."),
        ("pooled-services/p/s", "."),
        ("p/s", "p/s"),
    ],
)
def test_repository_root_without_git(tmp_path, layout, root):
    assert repository_root(tmp_path / layout) == tmp_path / root
    (tmp_path / ".git").mkdir()
    assert repository_root(tmp_path / layout) == tmp_path
