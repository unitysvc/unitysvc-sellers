"""``client.templates`` — the pooled service-template catalog.

Wraps the seller-tagged ``/v1/seller/templates`` operations: ``list`` and ``get``
expose templates and their parameter schemas, ``upload`` publishes your own.
``client.services.create_from_template`` and ``usvc seller specs upload`` can render one of
those templates into a normal seller service.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from uuid import UUID

from ._http import unwrap

if TYPE_CHECKING:
    from ._generated.client import AuthenticatedClient


class Templates:
    """The service-template catalog, and publishing your own."""

    def __init__(self, client: AuthenticatedClient) -> None:
        self._client = client

    def list(
        self,
        *,
        skip: int = 0,
        limit: int = 100,
        service_type: Any | None = None,
        owned: bool = False,
    ) -> Any:
        """List the templates this seller can instantiate; ``owned`` lists only your own, every version."""
        from ._generated.api.seller_templates import (
            seller_templates_list_seller_templates as op,
        )
        from ._generated.types import UNSET

        return unwrap(
            op.sync_detailed(
                client=self._client,
                skip=skip,
                limit=limit,
                service_type=service_type if service_type is not None else UNSET,
                owned=owned,
            )
        )

    def get(self, template_id: str | UUID) -> Any:
        """Fetch one template by id, ``<account>/<name>`` or ``<account>/<name>:<template_id>``."""
        from ._generated.api.seller_templates import (
            seller_templates_get_seller_template as op,
        )

        return unwrap(op.sync_detailed(str(template_id), client=self._client))

    def upload(
        self,
        *,
        name: str,
        offering_template: str,
        listing_template: str,
        provider_template: str,
        parameter_schema: dict[str, Any],
        constants: dict[str, Any] | None = None,
        template_id: str | UUID | None = None,
    ) -> Any:
        """Publish one of your templates and get its ``template_id``.

        Identical content returns the existing version; changed content is a new one.
        ``template_id`` is the id to keep if the platform has no record of it.
        """
        from ._generated.api.seller_templates import seller_templates_upload_seller_template as op
        from ._generated.models.seller_template_upload import SellerTemplateUpload

        body = SellerTemplateUpload.from_dict(
            {
                "name": name,
                "offering_template": offering_template,
                "listing_template": listing_template,
                "provider_template": provider_template,
                "parameter_schema": parameter_schema,
                "constants": constants or {},
                "template_id": str(template_id) if template_id else None,
            }
        )
        return unwrap(op.sync_detailed(client=self._client, body=body))
