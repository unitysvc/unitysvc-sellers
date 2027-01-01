"""Public seller SDK client.

The :class:`Client` is a thin facade over the auto-generated low-level
client in :mod:`unitysvc_sellers._generated`. It exposes resource
namespaces (``services``, ``enrollments``, ``promotions``, ``groups``,
``documents``, …)
that map 1:1 to the seller-tagged backend routes.

Example::

    from unitysvc_sellers import Client

    client = Client(api_key="svcpass_...")
    services = client.services.list()
    for service in services.data:
        print(service.name)

    # Or read credentials from the environment
    client = Client.from_env()
    client.services.list()

The seller context is encoded entirely in the API key, so no explicit
``seller_id`` is required. The default base URL points at the
production seller subdomain::

    https://seller.unitysvc.com/v1

The SDK's generated paths are semantic resource paths
(``/services/{id}``, ``/documents/{id}``, …) without any ``/seller``
wrapper — the seller scope is carried by the subdomain and the API
key. A single SDK release therefore works against any deployment
layout without regeneration; point ``base_url`` at whatever prefix the
deployment uses::

    # Production (default)
    Client(base_url="https://seller.unitysvc.com/v1")

    # Staging (seller-scoped subdomain)
    Client(base_url="https://seller.staging.unitysvc.com/v1")

    # Local development against a running backend
    Client(base_url="http://localhost:8000/v1/seller")

Override via the ``base_url`` constructor argument or the
``UNITYSVC_SELLER_API_URL`` environment variable.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import httpx

from ._generated.client import AuthenticatedClient as _LowLevelClient
from ._http import raise_on_non_json_error

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

    from .blogs import Blogs
    from .documents import Documents
    from .enrollments import Enrollments
    from .groups import Groups
    from .promotions import Promotions
    from .rooms import Rooms
    from .secrets import Secrets
    from .services import Services
    from .tasks import Tasks
    from .templates import Templates
    from .upload import UploadCounts, UploadResult

DEFAULT_SELLER_API_URL = "https://seller.unitysvc.com/v1"
ENV_SELLER_API_KEY = "UNITYSVC_SELLER_API_KEY"
ENV_SELLER_API_URL = "UNITYSVC_SELLER_API_URL"


class Client:
    """Synchronous seller SDK client.

    Args:
        api_key: A seller API key (``svcpass_...``). Encodes the seller
            context, so no separate ``seller_id`` is required.
        base_url: Override the default base URL. If not provided, falls
            back to the ``UNITYSVC_SELLER_API_URL`` environment variable, then
            to :data:`DEFAULT_SELLER_API_URL`.
        timeout: Per-request timeout in seconds. Default 30s.
        verify_ssl: Whether to verify TLS certificates. Default ``True``.
            Set to ``False`` only for local testing against a self-signed
            backend.
    """

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str | None = None,
        timeout: float | httpx.Timeout | None = 30.0,
        verify_ssl: bool = True,
    ) -> None:
        if not api_key:
            raise ValueError("api_key is required")

        resolved_base_url = base_url or os.environ.get(ENV_SELLER_API_URL) or DEFAULT_SELLER_API_URL

        if isinstance(timeout, (int, float)):
            timeout_obj = httpx.Timeout(float(timeout))
        else:
            timeout_obj = timeout  # type: ignore[assignment]

        self._client = _LowLevelClient(
            base_url=resolved_base_url,
            token=api_key,
            timeout=timeout_obj,
            verify_ssl=verify_ssl,
            raise_on_unexpected_status=False,
            httpx_args={"event_hooks": {"response": [raise_on_non_json_error]}},
        )
        self._api_key = api_key
        self._base_url = resolved_base_url

        # Lazy resource initialization happens on first attribute access
        # via the cached properties below.
        self._services: Services | None = None
        self._promotions: Promotions | None = None
        self._enrollments: Enrollments | None = None
        self._groups: Groups | None = None
        self._documents: Documents | None = None
        self._tasks: Tasks | None = None
        self._templates: Templates | None = None
        self._secrets: Secrets | None = None
        self._rooms: Rooms | None = None
        self._blogs: Blogs | None = None

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------
    @classmethod
    def from_env(cls, **kwargs: object) -> Client:
        """Construct a client from environment variables.

        Reads :data:`ENV_SELLER_API_KEY` (required) and :data:`ENV_SELLER_API_URL`
        (optional). Any extra keyword arguments are forwarded to the
        :class:`Client` constructor.
        """
        api_key = os.environ.get(ENV_SELLER_API_KEY)
        if not api_key:
            raise RuntimeError(
                f"Environment variable {ENV_SELLER_API_KEY} is not set. "
                f"Set it to a seller API key (svcpass_...) or pass api_key= explicitly."
            )
        return cls(api_key=api_key, **kwargs)  # type: ignore[arg-type]

    # ------------------------------------------------------------------
    # Resource namespaces (lazy)
    # ------------------------------------------------------------------
    @property
    def services(self) -> Services:
        if self._services is None:
            from .services import Services

            self._services = Services(self._client, parent=self)
        return self._services

    @property
    def promotions(self) -> Promotions:
        if self._promotions is None:
            from .promotions import Promotions

            self._promotions = Promotions(self._client, parent=self)
        return self._promotions

    @property
    def groups(self) -> Groups:
        if self._groups is None:
            from .groups import Groups

            self._groups = Groups(self._client, parent=self)
        return self._groups

    @property
    def enrollments(self) -> Enrollments:
        if self._enrollments is None:
            from .enrollments import Enrollments

            self._enrollments = Enrollments(self._client, parent=self)
        return self._enrollments

    @property
    def documents(self) -> Documents:
        if self._documents is None:
            from .documents import Documents

            self._documents = Documents(self._client)
        return self._documents

    @property
    def tasks(self) -> Tasks:
        if self._tasks is None:
            from .tasks import Tasks

            self._tasks = Tasks(self._client)
        return self._tasks

    @property
    def templates(self) -> Templates:
        if self._templates is None:
            from .templates import Templates

            self._templates = Templates(self._client)
        return self._templates

    @property
    def blogs(self) -> Blogs:
        """Blog posts your account drafts and submits."""
        if self._blogs is None:
            from .blogs import Blogs

            self._blogs = Blogs(self._client)
        return self._blogs

    @property
    def rooms(self) -> Rooms:
        """Rooms and messages for this account."""
        if self._rooms is None:
            from .rooms import Rooms

            self._rooms = Rooms(self._client)
        return self._rooms

    @property
    def secrets(self) -> Secrets:
        if self._secrets is None:
            from .secrets import Secrets

            self._secrets = Secrets(self._client)
        return self._secrets

    # ------------------------------------------------------------------
    # File storage
    # ------------------------------------------------------------------
    def upload_file(self, filename: str | Path) -> str:
        """Upload a file to content-addressed S3 storage.

        For Markdown (``.md``) files, local image and link references are
        uploaded first and the links are rewritten to
        ``${UNITYSVC_S3_BASE_URL}/{object_key}`` before the Markdown itself
        is uploaded.  All other file types are uploaded as-is.

        Returns the ``object_key`` (SHA-256 hash + extension).

        See :func:`unitysvc_sellers.storage.upload_file` for full docs.
        """
        from pathlib import Path as _Path

        from .storage import upload_file as _upload_file

        return _upload_file(self._client, _Path(str(filename)))

    # ------------------------------------------------------------------
    # High-level catalog upload
    # ------------------------------------------------------------------
    def upload(
        self,
        data_dir: str | Path,
        *,
        on_progress: Callable[[str, str, str, str], None] | None = None,
        name: str | None = None,
        auto_submit: bool = False,
        state: str | Path | None = None,
        force: bool = False,
        verify_remote: bool = True,
        wait_for_test: float | None = None,
        baseline: Mapping[str, tuple[str, str]] | None = None,
        baseline_label: str = "the baseline",
        no_source: bool = False,
        bundle: str | Path | None = None,
        sidecar: str | Path | None = None,
    ) -> UploadResult:
        """Upload services from a seller catalog directory.

        Thin wrapper around :func:`upload.upload_directory`. With ``state`` (a file path), a service whose
        authored files have not changed since its ingest last completed is not sent again; see
        :mod:`unitysvc_sellers.state`. With ``auto_submit`` and ``wait_for_test`` (seconds), it also waits
        for the platform's activation tests on each submitted service and returns their verdicts in
        ``UploadResult.tests``. Service folders and ``<name>.spec.zip`` files are sent as spec ZIPs;
        ``no_source`` sends folders as direct JSON, storing no files, and ``bundle`` sends one
        ZIP, with ``sidecar`` as its identity file.
        """
        from pathlib import Path as _Path

        from .upload import upload_directory

        return upload_directory(
            self,
            _Path(str(data_dir)),
            on_progress=on_progress,
            name=name,
            auto_submit=auto_submit,
            state_path=_Path(str(state)) if state is not None else None,
            force=force,
            verify_remote=verify_remote,
            wait_for_test=wait_for_test,
            baseline=baseline,
            baseline_label=baseline_label,
            no_source=no_source,
            bundle=_Path(str(bundle)) if bundle is not None else None,
            sidecar=_Path(str(sidecar)) if sidecar is not None else None,
        )

    def upload_promotions(
        self,
        data_dir: str | Path,
        *,
        on_progress: Callable[[str, str, str, str], None] | None = None,
    ) -> UploadCounts:
        """Upload promotion files from ``promotions/`` directory."""
        from pathlib import Path as _Path

        from .upload import upload_promotions

        return upload_promotions(self, _Path(str(data_dir)), on_progress=on_progress)

    def upload_groups(
        self,
        data_dir: str | Path,
        *,
        on_progress: Callable[[str, str, str, str], None] | None = None,
    ) -> UploadCounts:
        """Upload service-group files from ``groups/`` directory."""
        from pathlib import Path as _Path

        from .upload import upload_groups

        return upload_groups(self, _Path(str(data_dir)), on_progress=on_progress)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def close(self) -> None:
        """Close the underlying httpx client and release its connection pool."""
        # The generated client lazily creates an httpx.Client; close it if it exists.
        # Access the private attribute via the public method since the underlying
        # client object exposes the same name.
        try:
            self._client.get_httpx_client().close()
        except Exception:
            pass

    def __enter__(self) -> Client:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
