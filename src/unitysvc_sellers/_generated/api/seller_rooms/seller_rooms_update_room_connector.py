from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.http_validation_error import HTTPValidationError
from ...models.room_connector_update import RoomConnectorUpdate
from ...models.room_delivery import RoomDelivery
from ...types import UNSET, Response, Unset


def _get_kwargs(
    target: str,
    name: str,
    *,
    body: RoomConnectorUpdate,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    if not isinstance(authorization, Unset):
        headers["authorization"] = authorization

    if not isinstance(x_role_id, Unset):
        headers["x-role-id"] = x_role_id

    _kwargs: dict[str, Any] = {
        "method": "patch",
        "url": "/rooms/{target}/connectors/{name}".format(
            target=quote(str(target), safe=""),
            name=quote(str(name), safe=""),
        ),
    }

    _kwargs["json"] = body.to_dict()

    headers["Content-Type"] = "application/json"

    _kwargs["headers"] = headers
    return _kwargs


def _parse_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> HTTPValidationError | RoomDelivery | None:
    if response.status_code == 200:
        response_200 = RoomDelivery.from_dict(response.json())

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
) -> Response[HTTPValidationError | RoomDelivery]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    target: str,
    name: str,
    *,
    client: AuthenticatedClient | Client,
    body: RoomConnectorUpdate,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> Response[HTTPValidationError | RoomDelivery]:
    """Update Room Connector

     Change one connector's notify, email or inbound service (``post``,
    null to clear); other connectors are kept. ``{name}`` is the
    connector's id (its exact name still works). A member who is not an
    editor may turn their own connector's notify and email on or off.

    Args:
        target (str):
        name (str):
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):
        body (RoomConnectorUpdate): Fields left out keep their value; null turns a channel off.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[HTTPValidationError | RoomDelivery]
    """

    kwargs = _get_kwargs(
        target=target,
        name=name,
        body=body,
        authorization=authorization,
        x_role_id=x_role_id,
    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    target: str,
    name: str,
    *,
    client: AuthenticatedClient | Client,
    body: RoomConnectorUpdate,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> HTTPValidationError | RoomDelivery | None:
    """Update Room Connector

     Change one connector's notify, email or inbound service (``post``,
    null to clear); other connectors are kept. ``{name}`` is the
    connector's id (its exact name still works). A member who is not an
    editor may turn their own connector's notify and email on or off.

    Args:
        target (str):
        name (str):
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):
        body (RoomConnectorUpdate): Fields left out keep their value; null turns a channel off.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        HTTPValidationError | RoomDelivery
    """

    return sync_detailed(
        target=target,
        name=name,
        client=client,
        body=body,
        authorization=authorization,
        x_role_id=x_role_id,
    ).parsed


async def asyncio_detailed(
    target: str,
    name: str,
    *,
    client: AuthenticatedClient | Client,
    body: RoomConnectorUpdate,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> Response[HTTPValidationError | RoomDelivery]:
    """Update Room Connector

     Change one connector's notify, email or inbound service (``post``,
    null to clear); other connectors are kept. ``{name}`` is the
    connector's id (its exact name still works). A member who is not an
    editor may turn their own connector's notify and email on or off.

    Args:
        target (str):
        name (str):
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):
        body (RoomConnectorUpdate): Fields left out keep their value; null turns a channel off.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[HTTPValidationError | RoomDelivery]
    """

    kwargs = _get_kwargs(
        target=target,
        name=name,
        body=body,
        authorization=authorization,
        x_role_id=x_role_id,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    target: str,
    name: str,
    *,
    client: AuthenticatedClient | Client,
    body: RoomConnectorUpdate,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> HTTPValidationError | RoomDelivery | None:
    """Update Room Connector

     Change one connector's notify, email or inbound service (``post``,
    null to clear); other connectors are kept. ``{name}`` is the
    connector's id (its exact name still works). A member who is not an
    editor may turn their own connector's notify and email on or off.

    Args:
        target (str):
        name (str):
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):
        body (RoomConnectorUpdate): Fields left out keep their value; null turns a channel off.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        HTTPValidationError | RoomDelivery
    """

    return (
        await asyncio_detailed(
            target=target,
            name=name,
            client=client,
            body=body,
            authorization=authorization,
            x_role_id=x_role_id,
        )
    ).parsed
