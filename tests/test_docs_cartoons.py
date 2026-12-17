"""The chooser page's cartoons, and the script that checks their addresses."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.docs_tools import cartoons

NAMES = (
    "t1-ads-only",
    "t2-metered-gateway",
    "t2-byok",
    "t2-byoe",
    "t3-per-customer-gateway",
    "t4-hosted-app",
    "t5-off-gateway-app",
    "t6-own-app-billed-here",
    "t7-human-services",
)


def test_page_shows_the_nine_cartoons_with_alt_text() -> None:
    images = cartoons.images(cartoons.PAGE.read_text(encoding="utf-8"))
    assert [url for _, url in images] == [f"https://unitysvc.com/docs/service-models/{name}.svg" for name in NAMES]
    assert all(alt.strip() for alt, _ in images)


def _page(tmp_path: Path, text: str) -> Path:
    page = tmp_path / "page.md"
    page.write_text(text, encoding="utf-8")
    return page


def test_passes_when_every_image_is_an_svg(tmp_path: Path) -> None:
    page = _page(tmp_path, "![a](https://x.test/a.svg){ width=600 }\n")
    assert cartoons.main(page, lambda url: (200, "image/svg+xml; charset=utf-8")) == 0


def test_fails_on_an_image_that_is_missing_or_not_an_svg(tmp_path: Path) -> None:
    page = _page(tmp_path, "![a](https://x.test/a.svg)\n![b](https://x.test/b.svg)\n")
    for bad in [(404, "image/svg+xml"), (200, "text/html")]:
        answers = {"https://x.test/a.svg": (200, "image/svg+xml"), "https://x.test/b.svg": bad}
        assert cartoons.main(page, answers.__getitem__) == 1


def test_fails_on_a_page_without_images(tmp_path: Path) -> None:
    assert cartoons.main(_page(tmp_path, "no images\n"), lambda url: (200, "image/svg+xml")) == 1


@pytest.mark.parametrize(
    ("statuses", "asked", "final"),
    [
        ([0, 503, 200], 3, 200),  # recovers on the second retry
        ([500, 0, 502, 200], 3, 502),  # gives up after two retries
        ([404, 200], 1, 404),  # a missing image is not retried
    ],
)
def test_retries_twice_on_no_connection_or_a_server_error(
    monkeypatch: pytest.MonkeyPatch, statuses: list[int], asked: int, final: int
) -> None:
    monkeypatch.setattr(cartoons.time, "sleep", lambda seconds: None)
    calls: list[str] = []

    def get(url: str) -> tuple[int, str]:
        calls.append(url)
        return statuses[len(calls) - 1], "image/svg+xml"

    assert cartoons.fetch_retrying("https://x.test/a.svg", get)[0] == final
    assert len(calls) == asked
