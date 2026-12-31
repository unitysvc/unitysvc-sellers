"""``client.services`` — service catalog management.

Wraps the seller-tagged ``/v1/seller/services/*`` operations from the
generated low-level client. ``client.services.get(...)`` returns a
:class:`Service` active-record wrapper whose methods (``refresh``,
``update``, ``delete``, ``mark_pending``, ``submit``, ``run_tests``)
navigate without re-passing the service id; ``client.services.list(...)`` returns a
:class:`ServiceList` that's iterable directly so ``for svc in
services`` works alongside ``services.next_cursor`` /
``services.has_more`` for pagination.

Field access on a :class:`Service` is forwarded to the underlying
generated record (``ServicePublic`` for list items,
``ServiceDetailResponse`` for ``get()``), so ``svc.id``,
``svc.status``, ``svc.name`` etc. all work transparently.

The same operations remain available on the manager directly
(``client.services.update(service_id, ...)``); :class:`Service`
is just sugar that pre-binds the id.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any
from uuid import UUID

from ._http import parse_raw, raw_content, unwrap
from .exceptions import ResponseParseError

if TYPE_CHECKING:
    from ._generated.client import AuthenticatedClient
    from ._generated.models.body_services_upload import BodyServicesUpload
    from ._generated.models.platform_service_upload import PlatformServiceUpload
    from ._generated.models.service_delete_response import ServiceDeleteResponse
    from ._generated.models.service_detail_response import ServiceDetailResponse
    from ._generated.models.service_public import ServicePublic
    from ._generated.models.service_test_results_response import ServiceTestResultsResponse
    from ._generated.models.service_update_response import ServiceUpdateResponse
    from ._generated.models.service_upload_response import ServiceUploadResponse
    from ._generated.models.task_queued_response import TaskQueuedResponse
    from ._generated.models.test_run_output_response import TestRunOutputResponse
    from .client import Client


@dataclass(frozen=True)
class RunTestsIfaceResult:
    """One per (document × interface) row from a diagnostic run.

    Mirrors the row the platform's diagnostic run returns.  Fields are
    optional because the task payload omits them on success rows
    (stdout/stderr are stripped) and on skipped rows.
    """

    document_id: str
    document_title: str | None = None
    category: str | None = None
    interface_id: str | None = None
    interface_name: str | None = None
    status: str = ""
    exit_code: int | None = None
    error: str | None = None
    stdout: str | None = None
    stderr: str | None = None
    executed_at: str | None = None
    # Outcome of the gateway-then-upstream attribution:
    # gateway_pass | platform_fault | upstream_fault | gateway_only_fail | already_passed
    outcome: str | None = None
    # ``"success"`` | ``"script_failed"`` | … — the gateway-mode result string.
    gateway: str | None = None
    # When upstream fallback ran, this carries the upstream-mode probe summary
    # (the representative channel — a passing one if any).
    upstream: dict[str, Any] | None = None
    # Per upstream-access-channel probe summaries, keyed by channel name
    # (#1281/#1297).  A multi-channel service is probed once per channel; the
    # enrollment channel is probed via its ops enrollment.  ``upstream`` above
    # stays for back-compat; this carries the full per-channel breakdown.
    upstream_channels: dict[str, Any] | None = None
    # A container service is tested on its own instance, per channel, not through the gateway
    # (unitysvc/unitysvc#3016): ``mode`` is ``"container"`` and ``channel_name`` the channel; ``stdout``
    # carries the readiness and per-entry lines, and ``error`` says why a run failed.
    channel_name: str | None = None
    mode: str | None = None


@dataclass(frozen=True)
class RunTestsLinkResult:
    """One product link (offering ``details.links``) checked by a run (unitysvc#2873).

    The platform checks every declared link on every run and never saves the
    outcome; ``error`` says why an unreachable link failed.
    """

    name: str
    url: str
    ok: bool
    error: str | None = None


@dataclass(frozen=True)
class RunTestsResult:
    """Result of a server-side ``services.run_tests`` call.

    Wraps the task payload of a diagnostic run plus
    the ``task_id`` we polled, so consumers don't need to know about
    the underlying task surface.

    ``passed`` is the convenience boolean — ``True`` iff every executed
    (doc × iface) row reported ``status="success"`` and every product link
    in ``links`` answered.  Skipped rows (``outcome="already_passed"``)
    don't count against ``passed``.
    """

    task_id: str
    service_id: str
    status: str  # the top-level task status: "success" | "failure" | "error"
    outcome: str | None = None  # e.g. "no_executable_documents" or None on normal runs
    # Why the run could not happen, when the platform says (e.g. ``container_test_unavailable``).
    reason: str | None = None
    snapshot_status: str | None = None
    started_at: str | None = None
    completed_at: str | None = None
    success_count: int = 0
    fail_count: int = 0
    skipped_count: int = 0
    results: list[RunTestsIfaceResult] = field(default_factory=list)
    links: list[RunTestsLinkResult] = field(default_factory=list)
    # The raw task payload, kept around so callers can dig into fields
    # we haven't promoted to typed attributes yet.
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        """``True`` iff the diagnostic ran cleanly with zero failing rows and links."""
        return self.status == "success" and self.fail_count == 0 and all(link.ok for link in self.links)


def _resolve_channel_type(channel_type: str | None, listing_type: str | None) -> str | None:
    """Accept the retired ``listing_type`` name for the ``channel_type`` filter.

    The backend renamed this query parameter, widening it from "listing type"
    to "services offering a channel of this access method" (the value space
    gained ``enrollable``). Callers passing ``listing_type`` were already
    getting an unfiltered list — the backend had stopped reading the old name
    — so mapping it here restores the behaviour they asked for rather than
    preserving a silent no-op. ``channel_type`` wins if both are given.
    """
    return channel_type if channel_type is not None else listing_type


def _service_detail_payload(payload: Any) -> Any:
    """Normalize direct and enveloped service-detail response bodies."""
    if isinstance(payload, dict):
        for key in ("data", "service"):
            inner = payload.get(key)
            if isinstance(inner, dict):
                return inner
    return payload


def _parse_run_tests_payload(task_id: str, payload: dict[str, Any]) -> RunTestsResult:
    """Coerce the task-status dict from ``/tasks/{id}`` into a typed result.

    The backend's diagnostic task returns its summary in
    ``payload["result"]`` when the task succeeded.  When the
    task itself errored (status="failed"), there's no ``result`` —
    surface a minimal RunTestsResult with status="error" so callers
    can render the failure without crashing on missing keys.
    """
    if payload.get("status") == "failed":
        return RunTestsResult(
            task_id=task_id,
            service_id="",
            status="error",
            outcome=payload.get("error") or payload.get("message"),
            raw=payload,
        )

    body: dict[str, Any] = payload.get("result") or {}
    iface_results = [
        RunTestsIfaceResult(
            document_id=row.get("document_id", ""),
            document_title=row.get("document_title"),
            category=row.get("category"),
            interface_id=row.get("interface_id"),
            interface_name=row.get("interface_name"),
            status=row.get("status", ""),
            exit_code=row.get("exit_code"),
            error=row.get("error"),
            stdout=row.get("stdout"),
            stderr=row.get("stderr"),
            executed_at=row.get("executed_at"),
            outcome=row.get("outcome"),
            gateway=row.get("gateway"),
            upstream=row.get("upstream"),
            upstream_channels=row.get("upstream_channels"),
            channel_name=row.get("channel_name"),
            mode=row.get("mode"),
        )
        for row in (body.get("results") or [])
    ]
    return RunTestsResult(
        task_id=task_id,
        service_id=body.get("service_id", ""),
        status=body.get("status", "unknown"),
        outcome=body.get("outcome"),
        reason=body.get("reason"),
        snapshot_status=body.get("snapshot_status"),
        started_at=body.get("started_at"),
        completed_at=body.get("completed_at"),
        success_count=int(body.get("success_count") or 0),
        fail_count=int(body.get("fail_count") or 0),
        skipped_count=int(body.get("skipped_count") or 0),
        results=iface_results,
        links=[
            RunTestsLinkResult(
                name=str(row.get("name", "")),
                url=str(row.get("url", "")),
                ok=bool(row.get("ok")),
                error=row.get("error"),
            )
            for row in (body.get("links") or [])
        ],
        raw=payload,
    )


class Service:
    """Active-record wrapper around a seller service.

    Forwards field access (``svc.id``, ``svc.name``, ``svc.status``,
    ``svc.visibility``, …) to the underlying generated record via
    ``__getattr__`` — every attribute exposed on
    :class:`ServicePublic` / :class:`ServiceDetailResponse` is
    available unchanged. Adds methods that delegate to the parent
    :class:`Client`:

    - :meth:`refresh` — re-fetch the full record via ``services_get``.
    - :meth:`update` — patch fields (status, visibility, routing_vars,
      price). Same body shape as :meth:`Services.update`.
    - :meth:`delete` — remove the service.
    - :meth:`mark_pending` — make the service routable (``→ pending``)
      without running tests; a pure status change.
    - :meth:`submit` — submit for review: ``→ pending`` **and** run the
      activation test pipeline.
    - :meth:`run_tests` — queue a server-side diagnostic and block until
      complete; returns gateway-then-upstream attribution per (doc × iface).

    Returned by :meth:`Services.get` and as items inside
    :class:`ServiceList` from :meth:`Services.list`.
    """

    __slots__ = ("_raw", "_parent")

    def __init__(
        self,
        raw: ServicePublic | ServiceDetailResponse | dict[str, Any],
        parent: Client,
    ) -> None:
        object.__setattr__(self, "_raw", raw)
        object.__setattr__(self, "_parent", parent)

    def __getattr__(self, item: str) -> Any:
        raw = object.__getattribute__(self, "_raw")
        if isinstance(raw, dict):
            try:
                return raw[item]
            except KeyError as exc:
                raise AttributeError(item) from exc
        return getattr(raw, item)

    def __repr__(self) -> str:
        raw = object.__getattribute__(self, "_raw")
        if isinstance(raw, dict):
            service_id = raw.get("id") or raw.get("service_id")
            name = raw.get("name") or raw.get("service_name")
            status = raw.get("status")
        else:
            service_id = raw.id
            name = getattr(raw, "name", None)
            status = getattr(raw, "status", None)
        return f"<Service id={service_id!r} name={name!r} status={status!r}>"

    def _id(self) -> Any:
        raw = object.__getattribute__(self, "_raw")
        if isinstance(raw, dict):
            return raw.get("id") or raw.get("service_id")
        return raw.id

    def to_dict(self) -> dict[str, Any]:
        """Return the wrapped generated service model as a plain dict."""
        raw = object.__getattribute__(self, "_raw")
        if hasattr(raw, "to_dict"):
            return raw.to_dict()
        if isinstance(raw, dict):
            return dict(raw)
        if hasattr(raw, "__dict__"):
            return dict(raw.__dict__)
        return {"raw": repr(raw)}

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------
    def refresh(self) -> Service:
        """Re-fetch the service via ``services_get``.

        Returns a new :class:`Service` wrapping the fresh record.
        Useful after :meth:`update` / :meth:`submit` to observe
        server-side state transitions.
        """
        return self._parent.services.get(self._id())

    def run_tests(
        self,
        *,
        document_id: str | None = None,
        category: str | None = None,
        force: bool = False,
        poll_interval: float = 2.0,
        timeout: float = 600.0,
        on_progress: Callable[[str], None] | None = None,
    ) -> RunTestsResult:
        """Queue a server-side diagnostic and block until it completes.

        See :meth:`Services.run_tests` for the full argument and result
        documentation; this is the active-record shortcut that
        pre-binds the service id.
        """
        return self._parent.services.run_tests(
            self._id(),
            document_id=document_id,
            category=category,
            force=force,
            poll_interval=poll_interval,
            timeout=timeout,
            on_progress=on_progress,
        )

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------
    def update(self, body: dict[str, Any]) -> ServiceUpdateResponse:
        """Patch fields. See :meth:`Services.update` for the body shape."""
        return self._parent.services.update(self._id(), body)

    def delete(self, *, dryrun: bool = False) -> ServiceDeleteResponse:
        """Delete the service. See :meth:`Services.delete`."""
        return self._parent.services.delete(self._id(), dryrun=dryrun)

    def mark_pending(self) -> ServiceUpdateResponse:
        """Mark the service ``pending`` (routable) without running tests.

        A pure status change for ``draft`` / ``rejected`` / ``suspended``
        services — shortcut for ``update({"status": "pending"})``.  Use this to
        make a service routable for on-wire testing of code examples.  It does
        **not** run the activation test pipeline; see :meth:`submit` for that.
        """
        return self.update({"status": "pending"})

    def submit(self) -> ServiceUpdateResponse:
        """Submit for review — see :meth:`Services.submit_for_review`.

        Sets the service ``pending`` **and** runs the activation test pipeline
        that drives ``review`` / ``active`` / ``rejected``.  To make a service
        routable without testing, use :meth:`mark_pending` instead.
        """
        return self._parent.services.submit_for_review(self._id())


class ServiceList:
    """Cursor-paginated wrapper around a service list response.

    Iterable directly, so callers can write::

        services = client.services.list(limit=50)
        for svc in services:
            print(svc.id, svc.status)

    Pagination metadata is still on the object — ``services.data``,
    ``services.next_cursor``, ``services.has_more`` — for callers
    that need to advance manually. :meth:`next_page` returns the
    next page (or ``None`` if there are no more); for the common
    "iterate everything" case use :meth:`Services.iter_all`.
    """

    __slots__ = ("data", "next_cursor", "has_more", "_parent", "_list_kwargs")

    def __init__(
        self,
        data: list[Service],
        next_cursor: str | None,
        has_more: bool,
        *,
        parent: Client | None = None,
        list_kwargs: dict[str, Any] | None = None,
    ) -> None:
        self.data = data
        self.next_cursor = next_cursor
        self.has_more = has_more
        self._parent = parent
        self._list_kwargs = list_kwargs or {}

    def __iter__(self) -> Iterator[Service]:
        return iter(self.data)

    def __len__(self) -> int:
        return len(self.data)

    def __getitem__(self, idx: int) -> Service:
        return self.data[idx]

    def __bool__(self) -> bool:
        return bool(self.data)

    def __repr__(self) -> str:
        return f"<ServiceList n={len(self.data)} has_more={self.has_more}>"

    def next_page(self) -> ServiceList | None:
        """Fetch the next page using ``next_cursor``, or ``None`` if exhausted."""
        if not self.has_more or self.next_cursor is None or self._parent is None:
            return None
        kwargs = dict(self._list_kwargs)
        kwargs["cursor"] = self.next_cursor
        return self._parent.services.list(**kwargs)


def _spec_upload_arguments(
    specs: bytes, service_status: dict[str, Any] | None, auto_submit: bool, idempotency_key: str | None
) -> dict[str, Any]:
    """The arguments of the generated ``POST /services/upload`` request."""
    from io import BytesIO

    from ._generated.models.body_services_upload_specs import BodyServicesUploadSpecs
    from ._generated.types import File

    body = BodyServicesUploadSpecs(
        specs=File(payload=BytesIO(specs), file_name="service.spec.zip", mime_type="application/zip"),
        auto_submit=auto_submit,
    )
    # Left unset rather than None, which would be sent as the text "None".
    if service_status:
        body.service_status = json.dumps(service_status, default=str)
    arguments: dict[str, Any] = {"body": body}
    if idempotency_key is not None:
        arguments["idempotency_key"] = idempotency_key
    return arguments


class Services:
    """Operations on the seller's service catalog (``/v1/seller/services``).

    Example::

        # Active-record style — preferred for chained calls
        for svc in client.services.list(limit=50):
            print(svc.id, svc.name, svc.status)
            if svc.status == "draft" and svc.is_complete:
                svc.submit()

        # Or the equivalent manager-style — by id
        client.services.update(service_id, {"status": "pending"})
        client.services.delete(service_id)
    """

    def __init__(self, client: AuthenticatedClient, *, parent: Client) -> None:
        self._client = client
        self._parent = parent

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------
    def list(
        self,
        *,
        cursor: str | None = None,
        limit: int = 50,
        status: str | None = None,
        visibility: str | None = None,
        service_type: str | None = None,
        channel_type: str | None = None,
        listing_type: str | None = None,
        name: str | None = None,
        provider: str | None = None,
        ids: list[UUID] | None = None,
    ) -> ServiceList:
        """List services owned by the authenticated seller.

        Cursor-paginated. Returns a :class:`ServiceList` that's
        iterable over :class:`Service` items and exposes
        ``next_cursor`` / ``has_more`` for manual pagination.
        For "iterate all pages" use :meth:`iter_all`.

        ``listing_type`` is the retired name for ``channel_type`` and is
        still accepted; see :func:`_resolve_channel_type`.
        """
        from ._generated.api.seller_services import services_list
        from ._generated.types import UNSET

        channel_type = _resolve_channel_type(channel_type, listing_type)

        raw = unwrap(
            services_list.sync_detailed(
                client=self._client,
                cursor=cursor if cursor is not None else UNSET,
                limit=limit,
                status=status if status is not None else UNSET,
                visibility=visibility if visibility is not None else UNSET,
                service_type=service_type if service_type is not None else UNSET,
                channel_type=channel_type if channel_type is not None else UNSET,
                name=name if name is not None else UNSET,
                provider=provider if provider is not None else UNSET,
                ids=ids if ids is not None else UNSET,
            )
        )
        return ServiceList(
            data=[Service(item, parent=self._parent) for item in raw.data],
            next_cursor=raw.next_cursor if isinstance(raw.next_cursor, str) else None,
            has_more=bool(raw.has_more),
            parent=self._parent,
            list_kwargs={
                "limit": limit,
                "status": status,
                "visibility": visibility,
                "service_type": service_type,
                "channel_type": channel_type,
                "name": name,
                "provider": provider,
                "ids": ids,
            },
        )

    def iter_all(
        self,
        *,
        limit: int = 50,
        status: str | None = None,
        visibility: str | None = None,
        service_type: str | None = None,
        channel_type: str | None = None,
        listing_type: str | None = None,
        name: str | None = None,
        provider: str | None = None,
    ) -> Iterable[Service]:
        """Iterate over all services across pages, auto-advancing the cursor.

        Convenience for the common "process everything in my catalog"
        loop — wraps :meth:`list` + ``next_page`` so callers don't
        thread cursors manually.
        """
        kwargs: dict[str, Any] = {
            "limit": limit,
            "status": status,
            "visibility": visibility,
            "service_type": service_type,
            "channel_type": _resolve_channel_type(channel_type, listing_type),
            "name": name,
            "provider": provider,
        }
        page: ServiceList | None = self.list(**kwargs)
        while page is not None:
            yield from page
            page = page.next_page()

    def get(self, service_id: str | UUID) -> Service:
        """Get the full record for a single service.

        Returns a :class:`Service` wrapping
        :class:`ServiceDetailResponse` — includes documents and
        interfaces alongside the bare service fields.
        """
        from ._generated.api.seller_services import services_get

        # The generated call decodes the 200 body internally, so a body that
        # does not match ``ServiceDetailResponse`` surfaces as a bare KeyError
        # from ``from_dict``. Translate it: callers catch SellerSDKError, not
        # whatever the generated layer happens to raise. The CLI's partial-id
        # resolver depends on this to fall through to its list-and-match path.
        try:
            response = services_get.sync_detailed(
                service_id=str(service_id),
                client=self._client,
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ResponseParseError(
                f"Could not decode the service detail response for {service_id}: {exc}",
                status_code=200,
            ) from exc
        raw = response.content and response.parsed is None and 200 <= int(response.status_code) < 300
        if raw:
            return Service(_service_detail_payload(json.loads(response.content.decode("utf-8"))), parent=self._parent)
        parsed = unwrap(response)
        return Service(_service_detail_payload(parsed), parent=self._parent)

    def run_tests(
        self,
        service_id: str | UUID,
        *,
        document_id: str | None = None,
        category: str | None = None,
        force: bool = False,
        poll_interval: float = 2.0,
        timeout: float = 600.0,
        on_progress: Callable[[str], None] | None = None,
    ) -> RunTestsResult:
        """Queue a server-side diagnostic and block until it completes.

        Calls ``POST /v1/seller/services/{id}/run-tests`` to queue a
        diagnostic run, then polls ``GET /v1/seller/tasks/{task_id}``
        until the task reaches a terminal state.  Returns the parsed task payload as a
        :class:`RunTestsResult`.

        The diagnostic runs every executable document (connectivity
        tests + code examples) across every active access interface
        inside the cluster — the same network environment customers
        hit — and falls back to an upstream-mode probe on any
        iface-level gateway failure so the result attributes the
        fault as ``platform_fault`` vs ``upstream_fault``.

        Args:
            service_id: UUID of the service to test.
            document_id: When set, restrict execution to one document.
            category: When set, restrict execution to documents of this
                category (e.g. ``"connectivity_test"``) — lets a
                post-deploy smoke test skip the more expensive
                ``code_example`` runs without first looking up a
                document id. Composable with ``document_id``.
            force: Re-execute documents whose per-iface result on
                ``meta.test.tests[iface_id].status`` was previously
                ``success``.  Default skips them.
            poll_interval: Seconds between task-status polls.
            timeout: Hard cap on total wait, including queue time.
            on_progress: Optional callback ``on_progress(status: str)``
                called every poll tick with the current task status
                string (``"pending"``, ``"running"``, …).  Use for
                a spinner / progress indicator.

        Returns:
            :class:`RunTestsResult` with per-(doc × iface) rows on
            ``.results`` and pass/fail counts on ``.success_count`` /
            ``.fail_count`` / ``.skipped_count``.  ``.passed`` is the
            convenience boolean.
        """
        from ._generated.api.seller_services import services_run_tests
        from ._generated.models.document_category_enum import (
            check_document_category_enum,
        )
        from ._generated.types import UNSET

        queued = unwrap(
            services_run_tests.sync_detailed(
                service_id=str(service_id),
                client=self._client,
                document_id=document_id if document_id is not None else UNSET,
                category=check_document_category_enum(category) if category is not None else UNSET,
                force=force,
            )
        )

        # Wrap tasks.wait()'s batch callback into the simpler
        # per-tick callback the run_tests API exposes.
        wrapped_on_update = None
        if on_progress is not None:

            def _wrapped(done: int, total: int, last_ids: list[str]) -> None:  # pragma: no cover - thin adapter
                # tasks.wait only fires on_update when a task hits a
                # terminal state, which for a single task means the
                # final tick.  We additionally poll the status
                # ourselves below to drive per-tick progress.
                _ = (done, total, last_ids)
                on_progress("completed")

            wrapped_on_update = _wrapped

        # Per-tick progress: tasks.wait doesn't expose a "every poll"
        # hook, so callers that want a spinner can subscribe via
        # on_progress and we'll drive it manually with a small inner
        # loop.  For simplicity in v1 we just wait() and emit a
        # single "completed"/"failed" tick at the end via the
        # wrapped on_update above.
        terminal = self._parent.tasks.wait(
            queued.task_id,
            timeout=timeout,
            poll_interval=poll_interval,
            on_update=wrapped_on_update,
        )

        return _parse_run_tests_payload(queued.task_id, terminal.get(queued.task_id) or {})

    # ------------------------------------------------------------------
    # Write — bulk upload
    # ------------------------------------------------------------------
    def upload(
        self,
        body: BodyServicesUpload | dict[str, Any],
        *,
        auto_submit: bool = False,
    ) -> TaskQueuedResponse:
        """Submit a service for ingestion.

        ``body`` is ``{"data": {provider_data, offering_data, listing_data},
        "service_status": {...}}`` — the authored content and the status sidecar
        (service.json) travel as separate fields.

        With ``auto_submit=True`` the freshly published draft is also submitted
        for review (validate → pending → run tests) in the same ingest task;
        otherwise (the default) it is left as a reviewable draft.
        """
        from ._generated.api.seller_services import services_upload
        from ._generated.models.body_services_upload import BodyServicesUpload

        if isinstance(body, dict):
            body = BodyServicesUpload.from_dict(body)

        return unwrap(
            services_upload.sync_detailed(
                client=self._client,
                body=body,
                auto_submit=auto_submit,
            )
        )

    def upload_specs(
        self,
        specs: bytes,
        *,
        service_status: dict[str, Any] | None = None,
        auto_submit: bool = False,
        idempotency_key: str | None = None,
    ) -> ServiceUploadResponse:
        """Upload one service as a ZIP of its spec files, which the platform keeps.

        ``specs`` is the archive: the provider, offering and listing files at its
        root plus the files they refer to (see
        :func:`unitysvc_sellers.spec_package.pack_service`). ``service_status`` is
        the content of the service's ``service.json``, sent beside the archive.
        Returns the queued ingest task. The platform checks the files' content in
        that task: invalid files end it as ``failed``, with the problems in its
        ``error``, and nothing is saved. A completed task's result carries
        ``service_id`` and, when the service was saved but later work failed,
        ``post_commit_errors``.
        """
        from ._generated.api.seller_services import services_upload_specs as op
        from ._generated.models.service_upload_response import ServiceUploadResponse

        request = op._get_kwargs(**_spec_upload_arguments(specs, service_status, auto_submit, idempotency_key))
        # Refusals carry a dict ``detail``, which the generated parser cannot read.
        return parse_raw(self._client.get_httpx_client().request(**request), ServiceUploadResponse)

    def download(self, service_id: str | UUID) -> bytes:
        """The spec ZIP a service was uploaded as.

        Raises :class:`~unitysvc_sellers.exceptions.NotFoundError` when the service
        has no stored files (uploaded as direct JSON, or managed by a template).
        """
        from ._generated.api.seller_services import services_download as op

        request = op._get_kwargs(service_id=str(service_id))
        return raw_content(self._client.get_httpx_client().request(**request))

    def upload_pooled_service(
        self,
        body: PlatformServiceUpload | dict[str, Any],
    ) -> ServiceUploadResponse:
        """Publish a pooled service together with its member template.

        ``body`` is ``{"service_data": {provider_data, offering_data,
        listing_data}, "service_status": {"service_id": ...} | None,
        "member_template": {...}}``. The listing declares the platform
        service's ``/p`` address; the member template is what other sellers
        instantiate to join it. Requires a trusted or partner seller. Returns
        the queued ingest task; its result carries ``service_id`` and
        ``member_template_id``.
        """
        from ._generated.api.seller_platform_services import platform_services_upload
        from ._generated.models.platform_service_upload import PlatformServiceUpload

        if isinstance(body, dict):
            body = PlatformServiceUpload.from_dict(body)

        return unwrap(platform_services_upload.sync_detailed(client=self._client, body=body))

    # ------------------------------------------------------------------
    # Write — render a platform template into a service
    # ------------------------------------------------------------------
    def create_from_template(
        self,
        template_id: str | UUID,
        *,
        parameters: dict[str, Any] | None = None,
        name: str | None = None,
        auto_submit: bool = False,
        service_id: str | UUID | None = None,
        idempotency_key: str | None = None,
    ) -> ServiceUploadResponse:
        """Create or revise a service from a platform template + parameters.

        The second constructor for a service, alongside :meth:`upload`: that one
        takes the whole provider + offering + listing payload, this one takes a
        template id plus parameters and lets the backend render the payload. Both
        queue the same ingest and return its ``task_id``.

        Renders into a **draft** service by default (matching the backend's
        ``auto_submit=false``); pass ``auto_submit=True`` to also submit that
        draft for review in the same call. Pass ``service_id`` to re-render an
        existing service previously created from the same template.

        There is no instance object — template parameters are recorded on the
        generated service's source metadata — so the response carries only the
        ingest ``task_id``.

        ``idempotency_key`` makes a retry safe: the key becomes the task id and
        is honoured for 24h, so replaying it returns the same task id instead of
        queueing a second render.
        """
        from ._generated.api.seller_services import services_create_from_template as op
        from ._generated.models.service_upload_response import ServiceUploadResponse
        from ._generated.models.template_instantiation_create import TemplateInstantiationCreate
        from ._generated.models.template_instantiation_create_parameters import (
            TemplateInstantiationCreateParameters,
        )

        body = TemplateInstantiationCreate(
            template_id=UUID(str(template_id)),
            parameters=TemplateInstantiationCreateParameters.from_dict(parameters or {}),
            auto_submit=auto_submit,
        )
        if name is not None:
            body.name = name
        if service_id is not None:
            body.service_id = UUID(str(service_id))

        extra: dict[str, Any] = {}
        if idempotency_key is not None:
            extra["idempotency_key"] = idempotency_key

        # Request built by the generated code, response parsed by us: this
        # route answers invalid parameters with a dict-shaped 422 detail that
        # the generated parser cannot read. See ``parse_raw``.
        request = op._get_kwargs(body=body, **extra)
        return parse_raw(self._client.get_httpx_client().request(**request), ServiceUploadResponse)

    def render_from_template(
        self,
        template_id: str | UUID,
        *,
        parameters: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Preview a template render without creating anything.

        The dry run of :meth:`create_from_template`. The returned
        provider/offering/listing data is suitable for
        ``usvc seller specs expand`` inspection output; it enqueues no ingest
        task and creates no platform records.
        """
        from ._generated.api.seller_services import services_render_from_template as op
        from ._generated.models.template_instantiation_render import TemplateInstantiationRender
        from ._generated.models.template_instantiation_render_parameters import (
            TemplateInstantiationRenderParameters,
        )
        from ._generated.models.template_instantiation_render_response import (
            TemplateInstantiationRenderResponse,
        )

        body = TemplateInstantiationRender(
            template_id=UUID(str(template_id)),
            parameters=TemplateInstantiationRenderParameters.from_dict(parameters or {}),
        )
        request = op._get_kwargs(body=body)
        return parse_raw(
            self._client.get_httpx_client().request(**request),
            TemplateInstantiationRenderResponse,
        ).to_dict()

    # ------------------------------------------------------------------
    # Write — update
    # ------------------------------------------------------------------
    def update(
        self,
        service_id: str | UUID,
        body: dict[str, Any],
    ) -> ServiceUpdateResponse:
        """Update a service — status, visibility, routing vars, and/or price.

        All fields are optional. Include only the fields you want to change.
        Multiple fields can be updated in a single request.

        The price key is ``price``, not ``list_price``: the platform ignores
        any other key without an error, so a ``list_price`` key changes
        nothing. ``price`` and ``routing_vars`` change only on an ``active``
        service, and not on one made from a template.

        Args:
            service_id: Service to update.
            body: Dict with any combination of::

                {"status": "pending"}
                {"visibility": "public"}
                {"routing_vars": {"region": "us-east"}}              # full replacement
                {"routing_vars": {"set": {"count": 1}}}              # partial update
                {"price": {"type": "constant", "price": "1"}}        # full replacement
                {"price": {"set": {"price": "2"}}}                   # partial update

        Example::

            # Set visibility and update price in one call
            client.services.update(service_id, {
                "visibility": "public",
                "price": {"type": "constant", "price": "1.00"},
            })
        """
        from ._generated.api.seller_services import services_update
        from ._generated.models.service_update import ServiceUpdate

        return unwrap(
            services_update.sync_detailed(
                service_id=str(service_id),
                client=self._client,
                body=ServiceUpdate.from_dict(body),
            )
        )

    # ------------------------------------------------------------------
    # Read — test results
    # ------------------------------------------------------------------
    def test_results(self, service_id: str | UUID) -> ServiceTestResultsResponse:
        """The service's recorded test runs and its admission verdict.

        Calls ``GET /v1/seller/services/{id}/test-results``. ``passed`` /
        ``error`` are the verdict review and activation use; ``runs`` are the
        runs that decide it (plus upstream probes, with no ``interface_id``);
        ``not_run`` are required runs that are missing (or, for a platform
        member, stale); ``skipped`` are documents marked skip. A platform
        member's runs are of its pooled service's documents, pinned to it —
        then ``platform_service_id`` / ``platform_service_name`` are set.
        """
        from ._generated.api.seller_services import services_test_results

        return unwrap(
            services_test_results.sync_detailed(
                service_id=str(service_id),
                client=self._client,
            )
        )

    def test_run_output(self, service_id: str | UUID, run_id: str | UUID) -> TestRunOutputResponse:
        """stdout, stderr, rendered script and masked env of one of the
        service's runs (``GET …/test-results/{run_id}/output``).
        ``expired=True`` means the output aged out of retention — re-run the
        test to reproduce it."""
        from ._generated.api.seller_services import services_test_run_output

        return unwrap(
            services_test_run_output.sync_detailed(
                service_id=str(service_id),
                run_id=UUID(str(run_id)),
                client=self._client,
            )
        )

    # ------------------------------------------------------------------
    # Write — submit for review
    # ------------------------------------------------------------------
    def submit_for_review(self, service_id: str | UUID) -> ServiceUpdateResponse:
        """Submit a service for review (``draft`` / ``rejected`` / ``suspended``
        → ``pending``) and run the activation test pipeline.

        Calls ``POST /v1/seller/services/{id}/submit``.  Unlike a plain
        ``update({"status": "pending"})`` (a pure "mark pending" status change),
        this validates the content and dispatches the gateway test job that
        drives the service to ``review`` / ``active`` / ``rejected``.

        - Duplicate content ⇒ a ``200`` no-op (status unchanged) — the response
          ``message`` explains why; idempotent re-submits don't churn the catalog.
        - Invalid content ⇒ raises (HTTP 400).
        """
        from ._generated.api.seller_services import services_submit

        return unwrap(
            services_submit.sync_detailed(
                service_id=str(service_id),
                client=self._client,
            )
        )

    # ------------------------------------------------------------------
    # Write — delete
    # ------------------------------------------------------------------
    def delete(
        self,
        service_id: str | UUID,
        *,
        dryrun: bool = False,
    ) -> ServiceDeleteResponse:
        """Delete a service."""
        from ._generated.api.seller_services import services_delete

        return unwrap(
            services_delete.sync_detailed(
                service_id=str(service_id),
                client=self._client,
                dryrun=dryrun,
            )
        )
