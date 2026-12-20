from http import HTTPStatus
from typing import Any

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.blog_posts_public import BlogPostsPublic
from ...models.blog_status_enum import BlogStatusEnum
from ...models.http_validation_error import HTTPValidationError
from ...types import UNSET, Response, Unset


def _get_kwargs(
    *,
    status: BlogStatusEnum | None | Unset = UNSET,
    slug: None | str | Unset = UNSET,
    skip: int | Unset = 0,
    limit: int | Unset = 20,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    if not isinstance(authorization, Unset):
        headers["authorization"] = authorization

    if not isinstance(x_role_id, Unset):
        headers["x-role-id"] = x_role_id

    params: dict[str, Any] = {}

    json_status: None | str | Unset
    if isinstance(status, Unset):
        json_status = UNSET
    elif isinstance(status, str):
        json_status = status
    else:
        json_status = status
    params["status"] = json_status

    json_slug: None | str | Unset
    if isinstance(slug, Unset):
        json_slug = UNSET
    else:
        json_slug = slug
    params["slug"] = json_slug

    params["skip"] = skip

    params["limit"] = limit

    params = {k: v for k, v in params.items() if v is not UNSET and v is not None}

    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/blog",
        "params": params,
    }

    _kwargs["headers"] = headers
    return _kwargs


def _parse_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> BlogPostsPublic | HTTPValidationError | None:
    if response.status_code == 200:
        response_200 = BlogPostsPublic.from_dict(response.json())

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
) -> Response[BlogPostsPublic | HTTPValidationError]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    *,
    client: AuthenticatedClient | Client,
    status: BlogStatusEnum | None | Unset = UNSET,
    slug: None | str | Unset = UNSET,
    skip: int | Unset = 0,
    limit: int | Unset = 20,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> Response[BlogPostsPublic | HTTPValidationError]:
    """List Posts

     List your account's blog posts.

    Args:
        status (BlogStatusEnum | None | Unset): Filter by status
        slug (None | str | Unset): Filter by exact slug
        skip (int | Unset):  Default: 0.
        limit (int | Unset):  Default: 20.
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[BlogPostsPublic | HTTPValidationError]
    """

    kwargs = _get_kwargs(
        status=status,
        slug=slug,
        skip=skip,
        limit=limit,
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
    status: BlogStatusEnum | None | Unset = UNSET,
    slug: None | str | Unset = UNSET,
    skip: int | Unset = 0,
    limit: int | Unset = 20,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> BlogPostsPublic | HTTPValidationError | None:
    """List Posts

     List your account's blog posts.

    Args:
        status (BlogStatusEnum | None | Unset): Filter by status
        slug (None | str | Unset): Filter by exact slug
        skip (int | Unset):  Default: 0.
        limit (int | Unset):  Default: 20.
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        BlogPostsPublic | HTTPValidationError
    """

    return sync_detailed(
        client=client,
        status=status,
        slug=slug,
        skip=skip,
        limit=limit,
        authorization=authorization,
        x_role_id=x_role_id,
    ).parsed


async def asyncio_detailed(
    *,
    client: AuthenticatedClient | Client,
    status: BlogStatusEnum | None | Unset = UNSET,
    slug: None | str | Unset = UNSET,
    skip: int | Unset = 0,
    limit: int | Unset = 20,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> Response[BlogPostsPublic | HTTPValidationError]:
    """List Posts

     List your account's blog posts.

    Args:
        status (BlogStatusEnum | None | Unset): Filter by status
        slug (None | str | Unset): Filter by exact slug
        skip (int | Unset):  Default: 0.
        limit (int | Unset):  Default: 20.
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[BlogPostsPublic | HTTPValidationError]
    """

    kwargs = _get_kwargs(
        status=status,
        slug=slug,
        skip=skip,
        limit=limit,
        authorization=authorization,
        x_role_id=x_role_id,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    *,
    client: AuthenticatedClient | Client,
    status: BlogStatusEnum | None | Unset = UNSET,
    slug: None | str | Unset = UNSET,
    skip: int | Unset = 0,
    limit: int | Unset = 20,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> BlogPostsPublic | HTTPValidationError | None:
    """List Posts

     List your account's blog posts.

    Args:
        status (BlogStatusEnum | None | Unset): Filter by status
        slug (None | str | Unset): Filter by exact slug
        skip (int | Unset):  Default: 0.
        limit (int | Unset):  Default: 20.
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        BlogPostsPublic | HTTPValidationError
    """

    return (
        await asyncio_detailed(
            client=client,
            status=status,
            slug=slug,
            skip=skip,
            limit=limit,
            authorization=authorization,
            x_role_id=x_role_id,
        )
    ).parsed
