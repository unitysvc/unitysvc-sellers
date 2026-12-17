"""The example spec folders under ``docs/examples/``, one per recipe, stay valid."""

import re
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from typer.testing import CliRunner

from unitysvc_sellers.cli import app

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "docs" / "examples"
RECIPE_PAGES = ROOT / "docs" / "recipes"
RECIPES = [
    "external-listing",
    "metered-gateway",
    "per-customer-gateway",
    "hosted-app",
    "me-services-app",
    "billed-app",
    "human-services",
]
# The recipes whose service has no gateway route and so brings its own test script.
SCRIPTED = ["me-services-app", "billed-app", "human-services"]


def test_every_recipe_has_an_example():
    assert set(RECIPES) <= {p.name for p in EXAMPLES.iterdir() if p.is_dir()}


@pytest.mark.parametrize("recipe", RECIPES)
def test_example_validates(recipe):
    result = CliRunner().invoke(app, ["specs", "validate", str(EXAMPLES / recipe)])
    assert result.exit_code == 0, result.output


_SNIPPET = re.compile(r'^\s*--8<-- "([^"]+)"\s*$', re.M)


def _snippets(page: Path) -> set[str]:
    return set(_SNIPPET.findall(page.read_text(encoding="utf-8")))


@pytest.mark.parametrize("recipe", RECIPES)
def test_recipe_page_includes_every_spec_file(recipe):
    """The page shows each TOML spec and its JSON copy, by snippet, so it cannot drift from them."""
    folder = EXAMPLES / recipe
    specs = sorted(folder.glob("specs/**/*.toml")) + sorted(folder.glob("json/specs/**/*.json"))
    assert specs, f"no spec files under {folder}"
    wanted = {path.relative_to(ROOT).as_posix() for path in specs}
    assert wanted <= _snippets(RECIPE_PAGES / f"{recipe}.md")


def test_every_snippet_on_a_recipe_page_exists():
    for page in RECIPE_PAGES.glob("*.md"):
        for snippet in _snippets(page):
            assert (ROOT / snippet).is_file(), f"{page.name}: {snippet}"


def test_platform_member_example_validates():
    folder = EXAMPLES / "platform-member"
    assert (folder / "templates").is_dir(), "a param file is found from the templates/ directory"
    assert not list(folder.rglob("*.toml")), "the recipe is JSON only"
    result = CliRunner().invoke(app, ["specs", "validate", str(folder)])
    assert result.exit_code == 0, result.output
    assert "1 system-template param file" in " ".join(result.output.split())


class _Ok(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture
def server_url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Ok)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/health"
    server.shutdown()
    server.server_close()


def _run_against(recipe: str, url: str, tmp_path: Path) -> int:
    """Run the recipe's connectivity script with its app URL replaced by ``url``."""
    (script,) = (EXAMPLES / recipe).glob("specs/*/*/connectivity.py")
    text, replaced = re.subn(r'^APP_URL = ".*"$', f'APP_URL = "{url}"', script.read_text(), flags=re.M)
    assert replaced == 1
    copy = tmp_path / "connectivity.py"
    copy.write_text(text)
    # An empty environment keeps a proxy setting from answering for the URL.
    return subprocess.run([sys.executable, str(copy)], env={}, capture_output=True, timeout=60).returncode


@pytest.mark.parametrize("recipe", SCRIPTED)
def test_script_passes_when_the_app_answers(recipe, server_url, tmp_path):
    assert _run_against(recipe, server_url, tmp_path) == 0


@pytest.mark.parametrize("recipe", SCRIPTED)
def test_script_fails_when_the_app_is_unreachable(recipe, tmp_path):
    # Port 1 on loopback: nothing listens there.
    assert _run_against(recipe, "http://127.0.0.1:1/health", tmp_path) != 0
