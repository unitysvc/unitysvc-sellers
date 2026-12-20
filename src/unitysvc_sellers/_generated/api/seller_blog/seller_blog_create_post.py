from http import HTTPStatus
from typing import Any

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.account_blog_post_create import AccountBlogPostCreate
from ...models.blog_post_public import BlogPostPublic
from ...models.http_validation_error import HTTPValidationError
from ...types import UNSET, Response, Unset


def _get_kwargs(
    *,
    body: AccountBlogPostCreate,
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
        "url": "/blog",
    }

    _kwargs["json"] = body.to_dict()

    headers["Content-Type"] = "application/json"

    _kwargs["headers"] = headers
    return _kwargs


def _parse_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> BlogPostPublic | HTTPValidationError | None:
    if response.status_code == 201:
        response_201 = BlogPostPublic.from_dict(response.json())

        return response_201

    if response.status_code == 422:
        response_422 = HTTPValidationError.from_dict(response.json())

        return response_422

    if client.raise_on_unexpected_status:
        raise errors.UnexpectedStatus(response.status_code, response.content)
    else:
        return None


def _build_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> Response[BlogPostPublic | HTTPValidationError]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    *,
    client: AuthenticatedClient | Client,
    body: AccountBlogPostCreate,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> Response[BlogPostPublic | HTTPValidationError]:
    """Create Post

     Create a draft. Preview it, then submit it for staff to publish.

    The author shown is your account's name.

    Args:
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):
        body (AccountBlogPostCreate): A post an account submits. It is always created as a draft,
            under the
            account's own name; only staff publish it or a later revision of it.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[BlogPostPublic | HTTPValidationError]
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
    body: AccountBlogPostCreate,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> BlogPostPublic | HTTPValidationError | None:
    """Create Post

     Create a draft. Preview it, then submit it for staff to publish.

    The author shown is your account's name.

    Args:
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):
        body (AccountBlogPostCreate): A post an account submits. It is always created as a draft,
            under the
            account's own name; only staff publish it or a later revision of it.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        BlogPostPublic | HTTPValidationError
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
    body: AccountBlogPostCreate,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> Response[BlogPostPublic | HTTPValidationError]:
    """Create Post

     Create a draft. Preview it, then submit it for staff to publish.

    The author shown is your account's name.

    Args:
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):
        body (AccountBlogPostCreate): A post an account submits. It is always created as a draft,
            under the
            account's own name; only staff publish it or a later revision of it.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[BlogPostPublic | HTTPValidationError]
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
    body: AccountBlogPostCreate,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> BlogPostPublic | HTTPValidationError | None:
    """Create Post

     Create a draft. Preview it, then submit it for staff to publish.

    The author shown is your account's name.

    Args:
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):
        body (AccountBlogPostCreate): A post an account submits. It is always created as a draft,
            under the
            account's own name; only staff publish it or a later revision of it.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        BlogPostPublic | HTTPValidationError
    """

    return (
        await asyncio_detailed(
            client=client,
            body=body,
            authorization=authorization,
            x_role_id=x_role_id,
        )
    ).parsed
