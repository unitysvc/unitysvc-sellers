"""High-level file upload helpers.

:func:`upload_file` uploads a single file to content-addressed S3 storage
and returns the ``object_key``.  For Markdown files it also scans for local
image and link references (both Markdown syntax and raw HTML ``<img>`` tags),
uploads those assets first, and rewrites the references to
``${UNITYSVC_S3_BASE_URL}/{object_key}`` before uploading the final Markdown.

The ``${UNITYSVC_S3_BASE_URL}`` placeholder is resolved by the platform at
read-time so the stored document stays deployment-agnostic.
"""

from __future__ import annotations

import hashlib
import mimetypes
from pathlib import Path
from typing import TYPE_CHECKING

import httpx
from unitysvc_core.preparation import S3_PLACEHOLDER, markdown_local_refs, rewrite_markdown_refs

# Streaming budget for presigned uploads: generous read/write, normal connect.
_STORAGE_TIMEOUT = httpx.Timeout(30.0, read=600.0, write=600.0)

if TYPE_CHECKING:
    from ._generated.client import AuthenticatedClient


def _collect_local_refs(text: str, base: Path) -> dict[str, Path]:
    """Return a mapping of {original_ref: resolved_absolute_path} for all
    local references found in *text* that resolve to existing files."""
    result: dict[str, Path] = {}
    for ref in markdown_local_refs(text):
        p = Path(ref)
        resolved = p if p.is_absolute() else (base / ref).resolve()
        if resolved.exists():
            result[ref] = resolved
    return result


class ContentHasher:
    """Stands in for the API client when a payload is built only to be fingerprinted.

    Building a service payload uploads every file it references and puts the returned object key in the
    payload. To decide whether a service changed (``usvc seller specs upload --state``) the payload must be
    built WITHOUT those uploads: a hasher answers each upload with the SHA-256 of the bytes it would have
    sent, so the payload has the shape of the real one, carries the content of every referenced file (and,
    for Markdown, of the assets it links, after the references are rewritten), and costs no request.
    """

    def __init__(self) -> None:
        # ``Client._client`` is what the upload helpers receive; a hasher is its own low-level client.
        self._client = self

    def object_key(self, data: bytes, file_name: str) -> str:
        return hashlib.sha256(data).hexdigest() + Path(file_name).suffix.lower()


def upload_bytes(client: AuthenticatedClient | ContentHasher, data: bytes, file_name: str, mime: str) -> str:
    """Upload raw bytes to content-addressed S3 storage; return the object_key."""
    if isinstance(client, ContentHasher):
        return client.object_key(data, file_name)

    from io import BytesIO

    from ._generated.api.seller.seller_upload_file import sync_detailed
    from ._generated.models.body_seller_upload_file import BodySellerUploadFile
    from ._generated.types import File

    body = BodySellerUploadFile(
        file=File(payload=BytesIO(data), file_name=file_name, mime_type=mime),
    )
    # The API client's default is a FLAT httpx.Timeout(30.0), which applies to
    # read as well — fine for JSON calls, wrong for streaming a file to S3.
    # files.py already uses a generous read/write budget for exactly this
    # reason; this path was still on the 30s default and failed a nebius
    # upload at exactly 30s while the backend was busy ingesting 11 catalogs:
    #   Failed to upload '.../request-template-v1.json' to S3:
    #   The read operation timed out
    response = sync_detailed(client=client.with_timeout(_STORAGE_TIMEOUT), body=body)
    if response.parsed is None or not hasattr(response.parsed, "object_key"):
        raise RuntimeError(f"Upload failed for {file_name}: HTTP {response.status_code} — {response.content!r}")
    return response.parsed.object_key  # type: ignore[union-attr]


def _upload_one(client: AuthenticatedClient | ContentHasher, path: Path) -> str:
    """Upload a single file and return its object_key."""
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return upload_bytes(client, path.read_bytes(), path.name, mime)


def _process_markdown(client: AuthenticatedClient | ContentHasher, md_path: Path) -> bytes:
    """Upload all local assets referenced in a Markdown file and rewrite links.

    Handles both Markdown syntax (``![alt](path)``, ``[text](path)``) and
    raw HTML ``<img src="path">`` tags.  For each local reference that
    resolves to an existing file:

    1. Upload the asset via ``POST /upload``.
    2. Replace every occurrence of that path with
       ``${UNITYSVC_S3_BASE_URL}/{object_key}``.

    Returns the rewritten Markdown as bytes.
    """
    text = md_path.read_text(encoding="utf-8")
    local_refs = _collect_local_refs(text, md_path.parent)

    # Upload each unique asset and build path → new_url mapping
    ref_to_url: dict[str, str] = {}
    for ref, resolved in local_refs.items():
        key = _upload_one(client, resolved)
        ref_to_url[ref] = f"{S3_PLACEHOLDER}/{key}"

    return rewrite_markdown_refs(text, ref_to_url).encode("utf-8")


def upload_file(
    client: AuthenticatedClient | ContentHasher,
    filename: str | Path,
) -> str:
    """Upload a file to content-addressed S3 storage.

    For plain files (scripts, binaries, images, …) the file is uploaded
    as-is and the ``object_key`` is returned.

    For Markdown (``.md``) files the function automatically scans the
    content for local image and link references (both Markdown syntax and
    raw HTML ``<img>`` tags), uploads each referenced asset first, rewrites
    those references to ``${UNITYSVC_S3_BASE_URL}/{object_key}``, and then
    uploads the rewritten Markdown.

    All files are stored as publicly readable — access control is enforced
    at the document/service level, not the storage object level.

    Args:
        client: Authenticated low-level client (``Client._client``).
        filename: Path to the file to upload.

    Returns:
        The content-addressed ``object_key`` (SHA-256 hash + extension).
        Build the public URL as ``{s3_base_url}/{object_key}``.

    Raises:
        FileNotFoundError: If ``filename`` does not exist.
        RuntimeError: If the backend rejects the upload.
    """
    path = Path(filename)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    if path.suffix.lower() == ".md":
        content = _process_markdown(client, path)
        return upload_bytes(client, content, path.name, "text/markdown")

    return _upload_one(client, path)
