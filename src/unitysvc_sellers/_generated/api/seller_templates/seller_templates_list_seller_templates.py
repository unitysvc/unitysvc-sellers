from http import HTTPStatus
from typing import Any

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.http_validation_error import HTTPValidationError
from ...models.service_template_summaries_public import ServiceTemplateSummariesPublic
from ...models.service_type_enum import ServiceTypeEnum
from ...types import UNSET, Response, Unset


def _get_kwargs(
    *,
    skip: int | Unset = 0,
    limit: int | Unset = 100,
    service_type: None | ServiceTypeEnum | Unset = UNSET,
    owned: bool | Unset = False,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    if not isinstance(authorization, Unset):
        headers["authorization"] = authorization

    if not isinstance(x_role_id, Unset):
        headers["x-role-id"] = x_role_id

    params: dict[str, Any] = {}

    params["skip"] = skip

    params["limit"] = limit

    json_service_type: None | str | Unset
    if isinstance(service_type, Unset):
        json_service_type = UNSET
    elif isinstance(service_type, str):
        json_service_type = service_type
    else:
        json_service_type = service_type
    params["service_type"] = json_service_type

    params["owned"] = owned

    params = {k: v for k, v in params.items() if v is not UNSET and v is not None}

    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/templates",
        "params": params,
    }

    _kwargs["headers"] = headers
    return _kwargs


def _parse_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> HTTPValidationError | ServiceTemplateSummariesPublic | None:
    if response.status_code == 200:
        response_200 = ServiceTemplateSummariesPublic.from_dict(response.json())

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
) -> Response[HTTPValidationError | ServiceTemplateSummariesPublic]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    *,
    client: AuthenticatedClient | Client,
    skip: int | Unset = 0,
    limit: int | Unset = 100,
    service_type: None | ServiceTypeEnum | Unset = UNSET,
    owned: bool | Unset = False,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> Response[HTTPValidationError | ServiceTemplateSummariesPublic]:
    """List Seller Templates

     List the templates you can create services from.

    One row per template: the current ``active`` version of the platform's,
    of member templates and of your own. Another seller's template is named by
    reference instead. Member templates of platform services still awaiting
    approval are left out (#2569).

    Args:
        skip (int | Unset):  Default: 0.
        limit (int | Unset):  Default: 100.
        service_type (None | ServiceTypeEnum | Unset): Filter by service type
        owned (bool | Unset): Only your own templates, every version and status. Default: False.
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[HTTPValidationError | ServiceTemplateSummariesPublic]
    """

    kwargs = _get_kwargs(
        skip=skip,
        limit=limit,
        service_type=service_type,
        owned=owned,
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
    skip: int | Unset = 0,
    limit: int | Unset = 100,
    service_type: None | ServiceTypeEnum | Unset = UNSET,
    owned: bool | Unset = False,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> HTTPValidationError | ServiceTemplateSummariesPublic | None:
    """List Seller Templates

     List the templates you can create services from.

    One row per template: the current ``active`` version of the platform's,
    of member templates and of your own. Another seller's template is named by
    reference instead. Member templates of platform services still awaiting
    approval are left out (#2569).

    Args:
        skip (int | Unset):  Default: 0.
        limit (int | Unset):  Default: 100.
        service_type (None | ServiceTypeEnum | Unset): Filter by service type
        owned (bool | Unset): Only your own templates, every version and status. Default: False.
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        HTTPValidationError | ServiceTemplateSummariesPublic
    """

    return sync_detailed(
        client=client,
        skip=skip,
        limit=limit,
        service_type=service_type,
        owned=owned,
        authorization=authorization,
        x_role_id=x_role_id,
    ).parsed


async def asyncio_detailed(
    *,
    client: AuthenticatedClient | Client,
    skip: int | Unset = 0,
    limit: int | Unset = 100,
    service_type: None | ServiceTypeEnum | Unset = UNSET,
    owned: bool | Unset = False,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> Response[HTTPValidationError | ServiceTemplateSummariesPublic]:
    """List Seller Templates

     List the templates you can create services from.

    One row per template: the current ``active`` version of the platform's,
    of member templates and of your own. Another seller's template is named by
    reference instead. Member templates of platform services still awaiting
    approval are left out (#2569).

    Args:
        skip (int | Unset):  Default: 0.
        limit (int | Unset):  Default: 100.
        service_type (None | ServiceTypeEnum | Unset): Filter by service type
        owned (bool | Unset): Only your own templates, every version and status. Default: False.
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[HTTPValidationError | ServiceTemplateSummariesPublic]
    """

    kwargs = _get_kwargs(
        skip=skip,
        limit=limit,
        service_type=service_type,
        owned=owned,
        authorization=authorization,
        x_role_id=x_role_id,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    *,
    client: AuthenticatedClient | Client,
    skip: int | Unset = 0,
    limit: int | Unset = 100,
    service_type: None | ServiceTypeEnum | Unset = UNSET,
    owned: bool | Unset = False,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> HTTPValidationError | ServiceTemplateSummariesPublic | None:
    """List Seller Templates

     List the templates you can create services from.

    One row per template: the current ``active`` version of the platform's,
    of member templates and of your own. Another seller's template is named by
    reference instead. Member templates of platform services still awaiting
    approval are left out (#2569).

    Args:
        skip (int | Unset):  Default: 0.
        limit (int | Unset):  Default: 100.
        service_type (None | ServiceTypeEnum | Unset): Filter by service type
        owned (bool | Unset): Only your own templates, every version and status. Default: False.
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        HTTPValidationError | ServiceTemplateSummariesPublic
    """

    return (
        await asyncio_detailed(
            client=client,
            skip=skip,
            limit=limit,
            service_type=service_type,
            owned=owned,
            authorization=authorization,
            x_role_id=x_role_id,
        )
    ).parsed
