"""Check that every image the service model chooser shows is still published.

The cartoons are drawn and served by unitysvc.com; no copy is kept here, so a
rename there is only caught by asking for each address::

    python scripts/docs_tools/cartoons.py
"""

from __future__ import annotations

import re
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

PAGE = Path(__file__).resolve().parents[2] / "docs" / "choose" / "service-models.md"

_IMAGE = re.compile(r"!\[([^\]]*)\]\((https?://[^)\s]+)")


def images(text: str) -> list[tuple[str, str]]:
    """Return ``(alt text, URL)`` for each remote Markdown image in ``text``."""
    return _IMAGE.findall(text)


def fetch(url: str) -> tuple[int, str]:
    """Return the status and content type the address answers with."""
    request = urllib.request.Request(url, headers={"User-Agent": "docs-check"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as error:
        return error.code, error.headers.get("Content-Type", "")
    except OSError as error:
        return 0, str(error)


def fetch_retrying(url: str, get: Callable[[str], tuple[int, str]] = fetch) -> tuple[int, str]:
    """Ask again, up to twice, after a failed connection or a server error."""
    status, content_type = get(url)
    for wait in (1, 3):
        if status and status < 500:
            break
        time.sleep(wait)
        status, content_type = get(url)
    return status, content_type


def main(page: Path = PAGE, get: Callable[[str], tuple[int, str]] = fetch_retrying) -> int:
    urls = [url for _, url in images(page.read_text(encoding="utf-8"))]
    if not urls:
        print(f"no images found in {page}")
        return 1
    failed = 0
    for url in urls:
        status, content_type = get(url)
        if status != 200 or content_type.split(";")[0].strip() != "image/svg+xml":
            print(f"broken: {url} ({status} {content_type})")
            failed += 1
    if failed:
        print(f"{failed} of {len(urls)} cartoon addresses are broken")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
