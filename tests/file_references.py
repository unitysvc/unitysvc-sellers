"""Core's file-reference resolution, called the way these tests do: on one dict and its folder."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from unitysvc_core.preparation import DiskReader, resolve_file_references


def resolve(data: dict[str, Any], base_path: Path, *, client: Any = None, **context: Any) -> dict[str, Any]:
    """Resolve ``data``'s file references; inline without a ``client``. ``../..`` is the furthest they reach."""
    root = base_path.parents[1]
    resolved, _ = resolve_file_references(
        data,
        DiskReader(root),
        base_path.relative_to(root).as_posix(),
        inline=client is None,
        **context,
    )
    return resolved
