"""The JSON copies of the examples are current, and the TOML labels match the element map."""

import re
import shutil
import tomllib
from pathlib import Path

import pytest
from docs_tools.element_map import EXAMPLES, errors, load_map
from docs_tools.examples import label_errors, sync_json
from typer.testing import CliRunner

from unitysvc_sellers.cli import app

ROOT = EXAMPLES["t1"].parents[3]
MAP = load_map()
JSON_FOLDERS = sorted(p.parent for p in ROOT.glob("*/json/specs/*/*/listing.json"))


def _write(path, text=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_json_copies_are_current():
    assert sync_json(ROOT, check=True) == [], "run: python scripts/docs_tools/examples.py"


def test_sync_converts_copies_and_removes_stale_files(tmp_path):
    folder = tmp_path / "recipe/specs/acme/app"
    _write(folder / "listing.toml", 'status = "ready"\nname = "café"\n')
    _write(folder / "connectivity.py", "pass\n")
    out = tmp_path / "recipe/json/specs/acme/app"
    stale = _write(out / "compose.yaml")

    changed = sync_json(tmp_path, check=True)
    assert changed == [out / "compose.yaml", out / "connectivity.py", out / "listing.json"]
    assert stale.exists() and not (out / "listing.json").exists(), "check writes nothing"

    assert sync_json(tmp_path, check=False) == changed
    assert (out / "listing.json").read_text(encoding="utf-8") == '{\n  "name": "café",\n  "status": "ready"\n}\n'
    assert (out / "connectivity.py").read_text(encoding="utf-8") == "pass\n"
    assert not stale.exists()
    assert sync_json(tmp_path, check=True) == []


def test_sync_leaves_a_recipe_without_toml_alone(tmp_path):
    param = _write(tmp_path / "platform-member/params/acme.json", "{}")
    by_hand = _write(tmp_path / "platform-member/json/specs/acme/app/listing.json", "{}")
    assert sync_json(tmp_path, check=False) == []
    assert param.exists() and by_hand.exists()


def test_every_toml_example_has_a_json_copy():
    tomls = sorted(p.parent.relative_to(ROOT) for p in ROOT.glob("*/specs/*/*/listing.toml"))
    copies = [f.relative_to(ROOT) for f in JSON_FOLDERS]
    assert [Path(f.parts[0], *f.parts[2:]) for f in copies] == tomls


@pytest.mark.parametrize("folder", JSON_FOLDERS, ids=lambda f: f.name)
def test_json_folder_validates_alone(folder, tmp_path):
    shutil.copytree(folder, tmp_path / "specs" / folder.parent.name / folder.name)
    result = CliRunner().invoke(app, ["specs", "validate", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert errors(tmp_path) == []


@pytest.mark.parametrize("column", EXAMPLES)
def test_labels_match_the_map(column):
    assert label_errors(EXAMPLES[column], column, MAP) == []


@pytest.mark.parametrize(
    ("before", "after", "reported"),
    [
        ('status = "ready" # required', 'status = "ready" # optional', "listing.status"),
        ('status = "ready" # required', 'status = "ready"', "listing.status"),
        (
            '[documents."Connectivity test"] # required (2)',
            '[documents."Connectivity test"] # (2)',
            "listing.documents",
        ),
        ('access_method = "http"', 'access_method = "http" # required', "no map row"),
    ],
)
def test_a_wrong_label_is_reported(before, after, reported, tmp_path):
    folder = shutil.copytree(EXAMPLES["t2"], tmp_path / "chat-api")
    listing = folder / "listing.toml"
    text = listing.read_text(encoding="utf-8")
    assert before in text
    listing.write_text(text.replace(before, after), encoding="utf-8")
    (error,) = label_errors(folder, "t2", MAP)
    assert reported in error


def test_a_numbered_label_is_accepted(tmp_path):
    folder = shutil.copytree(EXAMPLES["t2"], tmp_path / "chat-api")
    listing = folder / "listing.toml"
    text = listing.read_text(encoding="utf-8")
    numbered = re.sub(r"# required$", "# required (9)", text, flags=re.M)
    assert numbered != text
    listing.write_text(numbered, encoding="utf-8")
    assert label_errors(folder, "t2", MAP) == []


def test_a_label_on_a_later_block_of_an_array_is_reported(tmp_path):
    folder = shutil.copytree(EXAMPLES["t6"], tmp_path / "reports")
    offering = folder / "offering.toml"
    lines = offering.read_text(encoding="utf-8").split("\n")
    header = "[[upstream_access_config.default.customer_access_requests]] # (2)!"
    lines[lines.index(header)] = header.replace("# (2)!", "# required (2)")
    offering.write_text("\n".join(lines), encoding="utf-8")
    (error,) = label_errors(folder, "t6", MAP)
    assert "takes no label" in error


def test_only_the_scripted_examples_bring_a_test_script():
    scripted = set()
    for column, folder in EXAMPLES.items():
        for toml in folder.glob("*.toml"):
            documents = tomllib.loads(toml.read_text(encoding="utf-8")).get("documents", {})
            if any("$doc_preset" not in d and "file_path" in d for d in documents.values()):
                scripted.add(column)
    assert scripted == {"t5", "t6", "t7"}
