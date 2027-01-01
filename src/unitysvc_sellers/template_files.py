"""The files of a local template, and how its services reach the platform.

``specs validate`` and ``specs upload`` share this, so what one accepts the
other sends.
"""

from __future__ import annotations

import re
from pathlib import Path

BODY_FILES = {
    "offering_template": "offering.json.j2",
    "listing_template": "listing.json.j2",
    "provider_template": "provider.json",
}
# A body that writes a file reference, or a local path in a field that upload turns into one.
_ATTACHMENT = re.compile(
    r"""["'](?:file_path|file_content)["']\s*:"""
    r"""|["'](?:logo|terms_of_service|instance_spec)["']\s*:\s*"""
    r"""(["'])(?!https?://)(?!\$)(?:(?!\1|\{).)+\1"""
)


def template_attaches_files(template_dir: Path) -> bool:
    """Whether a local template attaches files, which a template on the platform cannot.

    Such a template's services are sent as direct JSON. Read from the bodies, so
    every service of the template is sent the same way in a full run and in a
    partial one.
    """
    for name in BODY_FILES.values():
        path = template_dir / name
        if path.is_file() and _ATTACHMENT.search(path.read_text(encoding="utf-8", errors="replace")):
            return True
    return False
