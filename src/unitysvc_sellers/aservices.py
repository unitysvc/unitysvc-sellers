"""Async mirror of :mod:`services`.

Same active-record contract as the sync :class:`Service` /
:class:`ServiceList`, with ``async def`` methods that delegate to
the parent :class:`AsyncClient`.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Callable, Iterator
from typing import TYPE_CHECKING, Any
from uuid import UUID

from ._http import parse_raw, raw_content, unwrap
from .exceptions import ResponseParseError
from .services import (
    RunTestsResult,
    _parse_run_tests_payload,
    _resolve_channel_type,
    _service_detail_payload,
    _spec_upload_arguments,
)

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
    from .aclient import AsyncClient


class AsyncService:
    """Async active-record wrapper. See :class:`unitysvc_sellers.services.Service`."""

    __slots__ = ("_raw", "_parent")

    def __init__(
        self,
        raw: ServicePublic | ServiceDetailResponse | dict[str, Any],
        parent: AsyncClient,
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
        return f"<AsyncService id={service_id!r} name={name!r} status={status!r}>"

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

    async def refresh(self) -> AsyncService:
        return await self._parent.services.get(self._id())

    async def run_tests(
        self,
        *,
        document_id: str | None = None,
        category: str | None = None,
        force: bool = False,
        poll_interval: float = 2.0,
        timeout: float = 600.0,
        on_progress: Callable[[str], None] | None = None,
    ) -> RunTestsResult:
        """Async mirror of :meth:`unitysvc_sellers.services.Service.run_tests`."""
        return await self._parent.services.run_tests(
            self._id(),
            document_id=document_id,
            category=category,
            force=force,
            poll_interval=poll_interval,
            timeout=timeout,
            on_progress=on_progress,
        )

    async def update(self, body: dict[str, Any]) -> ServiceUpdateResponse:
        return await self._parent.services.update(self._id(), body)

    async def delete(self, *, dryrun: bool = False) -> ServiceDeleteResponse:
        return await self._parent.services.delete(self._id(), dryrun=dryrun)

    async def mark_pending(self) -> ServiceUpdateResponse:
        """Mark the service ``pending`` (routable) without running tests —
        a pure status change. See :meth:`Service.mark_pending` (sync)."""
        return await self.update({"status": "pending"})

    async def submit(self) -> ServiceUpdateResponse:
        """Submit for review — sets ``pending`` and runs the activation test
        pipeline. See :meth:`AsyncServices.submit_for_review`."""
        return await self._parent.services.submit_for_review(self._id())


class AsyncServiceList:
    """Async cursor-paginated wrapper.

    Iterable both synchronously over the current page (``for svc in
    services``) and asynchronously across all pages
    (``async for svc in services.iter_all()``). For one-page-at-a-time
    callers, ``services.next_cursor`` / ``services.has_more`` /
    :meth:`next_page` are still available.
    """

    __slots__ = ("data", "next_cursor", "has_more", "_parent", "_list_kwargs")

    def __init__(
        self,
        data: list[AsyncService],
        next_cursor: str | None,
        has_more: bool,
        *,
        parent: AsyncClient | None = None,
        list_kwargs: dict[str, Any] | None = None,
    ) -> None:
        self.data = data
        self.next_cursor = next_cursor
        self.has_more = has_more
        self._parent = parent
        self._list_kwargs = list_kwargs or {}

    def __iter__(self) -> Iterator[AsyncService]:
        return iter(self.data)

    def __len__(self) -> int:
        return len(self.data)

    def __getitem__(self, idx: int) -> AsyncService:
        return self.data[idx]

    def __bool__(self) -> bool:
        return bool(self.data)

    def __repr__(self) -> str:
        return f"<AsyncServiceList n={len(self.data)} has_more={self.has_more}>"

    async def next_page(self) -> AsyncServiceList | None:
        if not self.has_more or self.next_cursor is None or self._parent is None:
            return None
        kwargs = dict(self._list_kwargs)
        kwargs["cursor"] = self.next_cursor
        return await self._parent.services.list(**kwargs)


class AsyncServices:
    """Async operations on the seller's service catalog."""

    def __init__(self, client: AuthenticatedClient, *, parent: AsyncClient) -> None:
        self._client = client
        self._parent = parent

    async def list(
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
    ) -> AsyncServiceList:
        from ._generated.api.seller_services import services_list
        from ._generated.types import UNSET

        channel_type = _resolve_channel_type(channel_type, listing_type)

        raw = unwrap(
            await services_list.asyncio_detailed(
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
        return AsyncServiceList(
            data=[AsyncService(item, parent=self._parent) for item in raw.data],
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

    async def iter_all(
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
    ) -> AsyncIterator[AsyncService]:
        """Async-iterate over all services across pages."""
        kwargs: dict[str, Any] = {
            "limit": limit,
            "status": status,
            "visibility": visibility,
            "service_type": service_type,
            "channel_type": _resolve_channel_type(channel_type, listing_type),
            "name": name,
            "provider": provider,
        }
        page: AsyncServiceList | None = await self.list(**kwargs)
        while page is not None:
            for item in page:
                yield item
            page = await page.next_page()

    async def get(self, service_id: str | UUID) -> AsyncService:
        from ._generated.api.seller_services import services_get

        # See ``Services.get`` — same translation, same reason.
        try:
            response = await services_get.asyncio_detailed(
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
            return AsyncService(
                _service_detail_payload(json.loads(response.content.decode("utf-8"))), parent=self._parent
            )
        parsed = unwrap(response)
        return AsyncService(_service_detail_payload(parsed), parent=self._parent)

    async def run_tests(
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
        """Async mirror of :meth:`unitysvc_sellers.services.Services.run_tests`.

        See the sync version for the full argument and result
        documentation.  Composes the async generated client call with
        :meth:`AsyncTasks.wait` for the polling primitive.
        """
        from ._generated.api.seller_services import services_run_tests
        from ._generated.models.document_category_enum import (
            check_document_category_enum,
        )
        from ._generated.types import UNSET

        queued = unwrap(
            await services_run_tests.asyncio_detailed(
                service_id=str(service_id),
                client=self._client,
                document_id=document_id if document_id is not None else UNSET,
                category=check_document_category_enum(category) if category is not None else UNSET,
                force=force,
            )
        )

        wrapped_on_update = None
        if on_progress is not None:

            def _wrapped(done: int, total: int, last_ids: list[str]) -> None:  # pragma: no cover - thin adapter
                _ = (done, total, last_ids)
                on_progress("completed")

            wrapped_on_update = _wrapped

        terminal = await self._parent.tasks.wait(
            queued.task_id,
            timeout=timeout,
            poll_interval=poll_interval,
            on_update=wrapped_on_update,
        )

        return _parse_run_tests_payload(queued.task_id, terminal.get(queued.task_id) or {})

    async def upload(
        self,
        body: BodyServicesUpload | dict[str, Any],
        *,
        auto_submit: bool = False,
    ) -> TaskQueuedResponse:
        """Submit a service for ingestion.

        With ``auto_submit=True`` the freshly published draft is also submitted
        for review (validate → pending → run tests) in the same ingest task;
        otherwise (the default) it is left as a reviewable draft.
        """
        from ._generated.api.seller_services import services_upload
        from ._generated.models.body_services_upload import BodyServicesUpload

        if isinstance(body, dict):
            body = BodyServicesUpload.from_dict(body)

        return unwrap(
            await services_upload.asyncio_detailed(
                client=self._client,
                body=body,
                auto_submit=auto_submit,
            )
        )

    async def upload_specs(
        self,
        specs: bytes,
        *,
        service_status: dict[str, Any] | None = None,
        auto_submit: bool = False,
        idempotency_key: str | None = None,
    ) -> ServiceUploadResponse:
        """See :meth:`unitysvc_sellers.services.Services.upload_specs`."""
        from ._generated.api.seller_services import services_upload_specs as op
        from ._generated.models.service_upload_response import ServiceUploadResponse

        request = op._get_kwargs(**_spec_upload_arguments(specs, service_status, auto_submit, idempotency_key))
        # Refusals carry a dict ``detail``, which the generated parser cannot read.
        return parse_raw(await self._client.get_async_httpx_client().request(**request), ServiceUploadResponse)

    async def download(self, service_id: str | UUID) -> bytes:
        """See :meth:`unitysvc_sellers.services.Services.download`."""
        from ._generated.api.seller_services import services_download as op

        request = op._get_kwargs(service_id=str(service_id))
        return raw_content(await self._client.get_async_httpx_client().request(**request))

    async def upload_pooled_service(
        self,
        body: PlatformServiceUpload | dict[str, Any],
    ) -> ServiceUploadResponse:
        """Publish a pooled service together with its member template.

        See :meth:`unitysvc_sellers.services.Services.upload_pooled_service`.
        """
        from ._generated.api.seller_platform_services import platform_services_upload
        from ._generated.models.platform_service_upload import PlatformServiceUpload

        if isinstance(body, dict):
            body = PlatformServiceUpload.from_dict(body)

        return unwrap(await platform_services_upload.asyncio_detailed(client=self._client, body=body))

    async def create_from_template(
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

        Async mirror of :meth:`unitysvc_sellers.services.Services.create_from_template`.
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

        # See the sync twin: dict-shaped 422s need our own response parsing.
        request = op._get_kwargs(body=body, **extra)
        return parse_raw(
            await self._client.get_async_httpx_client().request(**request),
            ServiceUploadResponse,
        )

    async def render_from_template(
        self,
        template_id: str | UUID,
        *,
        parameters: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Preview a template render without creating anything.

        Async mirror of :meth:`unitysvc_sellers.services.Services.render_from_template`.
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
            await self._client.get_async_httpx_client().request(**request),
            TemplateInstantiationRenderResponse,
        ).to_dict()

    async def update(
        self,
        service_id: str | UUID,
        body: dict[str, Any],
    ) -> ServiceUpdateResponse:
        """Update a service — status, visibility, routing vars, and/or price.

        The body is that of :meth:`unitysvc_sellers.services.Services.update`.
        The price key is ``price``, not ``list_price``: the platform ignores
        any other key without an error, so a ``list_price`` key changes nothing.
        """
        from ._generated.api.seller_services import services_update
        from ._generated.models.service_update import ServiceUpdate

        return unwrap(
            await services_update.asyncio_detailed(
                service_id=str(service_id),
                client=self._client,
                body=ServiceUpdate.from_dict(body),
            )
        )

    async def test_results(self, service_id: str | UUID) -> ServiceTestResultsResponse:
        """See :meth:`unitysvc_sellers.services.Services.test_results`."""
        from ._generated.api.seller_services import services_test_results

        return unwrap(
            await services_test_results.asyncio_detailed(
                service_id=str(service_id),
                client=self._client,
            )
        )

    async def test_run_output(self, service_id: str | UUID, run_id: str | UUID) -> TestRunOutputResponse:
        """See :meth:`unitysvc_sellers.services.Services.test_run_output`."""
        from ._generated.api.seller_services import services_test_run_output

        return unwrap(
            await services_test_run_output.asyncio_detailed(
                service_id=str(service_id),
                run_id=UUID(str(run_id)),
                client=self._client,
            )
        )

    async def submit_for_review(self, service_id: str | UUID) -> ServiceUpdateResponse:
        """Submit a service for review (``draft`` / ``rejected`` / ``suspended``
        → ``pending``) and run the activation test pipeline.

        Calls ``POST /v1/seller/services/{id}/submit``.  See
        :meth:`unitysvc_sellers.services.Services.submit_for_review` for the
        full semantics (dup content → 200 no-op; invalid → raises).
        """
        from ._generated.api.seller_services import services_submit

        return unwrap(
            await services_submit.asyncio_detailed(
                service_id=str(service_id),
                client=self._client,
            )
        )

    async def delete(
        self,
        service_id: str | UUID,
        *,
        dryrun: bool = False,
    ) -> ServiceDeleteResponse:
        from ._generated.api.seller_services import services_delete

        return unwrap(
            await services_delete.asyncio_detailed(
                service_id=str(service_id),
                client=self._client,
                dryrun=dryrun,
            )
        )
