from http import HTTPStatus
from typing import Any

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.http_validation_error import HTTPValidationError
from ...models.seller_template_upload import SellerTemplateUpload
from ...models.seller_template_upload_response import SellerTemplateUploadResponse
from ...types import UNSET, Response, Unset


def _get_kwargs(
    *,
    body: SellerTemplateUpload,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    if not isinstance(authorization, Unset):
        headers["authorization"] = authorization

    if not isinstance(x_role_id, Unset):
        headers["x-role-id"] = x_role_id

    _kwargs: dict[str, Any] = {
        "method": "post",
        "url": "/templates",
    }

    _kwargs["json"] = body.to_dict()

    headers["Content-Type"] = "application/json"

    _kwargs["headers"] = headers
    return _kwargs


def _parse_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> HTTPValidationError | SellerTemplateUploadResponse | None:
    if response.status_code == 200:
        response_200 = SellerTemplateUploadResponse.from_dict(response.json())

        return response_200

    if response.status_code == 422:
        response_422 = HTTPValidationError.from_dict(response.json())

        return response_422

    if client.raise_on_unexpected_status:
        raise errors.UnexpectedStatus(response.status_code, response.content)
    else:
        return None


def _build_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> Response[HTTPValidationError | SellerTemplateUploadResponse]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    *,
    client: AuthenticatedClient | Client,
    body: SellerTemplateUpload,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> Response[HTTPValidationError | SellerTemplateUploadResponse]:
    """Upload Seller Template

     Publish one of your templates and get its ``template_id``.

    Identical content returns the existing id; changed content is a new,
    read-only version. Every parameter needs a ``default``, the default-only
    render must be a valid service, and files cannot be attached (use
    ``$doc_preset`` / ``$file_preset`` or an ``external_url``).

    Args:
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):
        body (SellerTemplateUpload): A seller's template. The first five fields after ``name`` are
            its
            content: changed content is a new version with a new id.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[HTTPValidationError | SellerTemplateUploadResponse]
    """

    kwargs = _get_kwargs(
        body=body,
        authorization=authorization,
        x_role_id=x_role_id,
    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    *,
    client: AuthenticatedClient | Client,
    body: SellerTemplateUpload,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> HTTPValidationError | SellerTemplateUploadResponse | None:
    """Upload Seller Template

     Publish one of your templates and get its ``template_id``.

    Identical content returns the existing id; changed content is a new,
    read-only version. Every parameter needs a ``default``, the default-only
    render must be a valid service, and files cannot be attached (use
    ``$doc_preset`` / ``$file_preset`` or an ``external_url``).

    Args:
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):
        body (SellerTemplateUpload): A seller's template. The first five fields after ``name`` are
            its
            content: changed content is a new version with a new id.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        HTTPValidationError | SellerTemplateUploadResponse
    """

    return sync_detailed(
        client=client,
        body=body,
        authorization=authorization,
        x_role_id=x_role_id,
    ).parsed


async def asyncio_detailed(
    *,
    client: AuthenticatedClient | Client,
    body: SellerTemplateUpload,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> Response[HTTPValidationError | SellerTemplateUploadResponse]:
    """Upload Seller Template

     Publish one of your templates and get its ``template_id``.

    Identical content returns the existing id; changed content is a new,
    read-only version. Every parameter needs a ``default``, the default-only
    render must be a valid service, and files cannot be attached (use
    ``$doc_preset`` / ``$file_preset`` or an ``external_url``).

    Args:
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):
        body (SellerTemplateUpload): A seller's template. The first five fields after ``name`` are
            its
            content: changed content is a new version with a new id.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[HTTPValidationError | SellerTemplateUploadResponse]
    """

    kwargs = _get_kwargs(
        body=body,
        authorization=authorization,
        x_role_id=x_role_id,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    *,
    client: AuthenticatedClient | Client,
    body: SellerTemplateUpload,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> HTTPValidationError | SellerTemplateUploadResponse | None:
    """Upload Seller Template

     Publish one of your templates and get its ``template_id``.

    Identical content returns the existing id; changed content is a new,
    read-only version. Every parameter needs a ``default``, the default-only
    render must be a valid service, and files cannot be attached (use
    ``$doc_preset`` / ``$file_preset`` or an ``external_url``).

    Args:
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):
        body (SellerTemplateUpload): A seller's template. The first five fields after ``name`` are
            its
            content: changed content is a new version with a new id.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        HTTPValidationError | SellerTemplateUploadResponse
    """

    return (
        await asyncio_detailed(
            client=client,
            body=body,
            authorization=authorization,
            x_role_id=x_role_id,
        )
    ).parsed
