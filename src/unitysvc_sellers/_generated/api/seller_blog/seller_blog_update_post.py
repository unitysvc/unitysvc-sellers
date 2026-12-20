from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.account_blog_post_update import AccountBlogPostUpdate
from ...models.blog_post_public import BlogPostPublic
from ...models.http_validation_error import HTTPValidationError
from ...types import UNSET, Response, Unset


def _get_kwargs(
    post_id: str,
    *,
    body: AccountBlogPostUpdate,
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
        "url": "/blog/{post_id}".format(
            post_id=quote(str(post_id), safe=""),
        ),
    }

    _kwargs["json"] = body.to_dict()

    headers["Content-Type"] = "application/json"

    _kwargs["headers"] = headers
    return _kwargs


def _parse_response(
    *, client: AuthenticatedClient | Client, response: httpx.Response
) -> BlogPostPublic | HTTPValidationError | None:
    if response.status_code == 200:
        response_200 = BlogPostPublic.from_dict(response.json())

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
) -> Response[BlogPostPublic | HTTPValidationError]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    post_id: str,
    *,
    client: AuthenticatedClient | Client,
    body: AccountBlogPostUpdate,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> Response[BlogPostPublic | HTTPValidationError]:
    """Update Post

     Change your draft, or draft a revision of your published post.

    A change takes a submitted post or revision back to draft: submit it
    again. Readers see a revision only once staff publish it.

    Args:
        post_id (str):
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):
        body (AccountBlogPostUpdate): Changes an account makes to its own draft. Omitted fields
            are kept.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[BlogPostPublic | HTTPValidationError]
    """

    kwargs = _get_kwargs(
        post_id=post_id,
        body=body,
        authorization=authorization,
        x_role_id=x_role_id,
    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    post_id: str,
    *,
    client: AuthenticatedClient | Client,
    body: AccountBlogPostUpdate,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> BlogPostPublic | HTTPValidationError | None:
    """Update Post

     Change your draft, or draft a revision of your published post.

    A change takes a submitted post or revision back to draft: submit it
    again. Readers see a revision only once staff publish it.

    Args:
        post_id (str):
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):
        body (AccountBlogPostUpdate): Changes an account makes to its own draft. Omitted fields
            are kept.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        BlogPostPublic | HTTPValidationError
    """

    return sync_detailed(
        post_id=post_id,
        client=client,
        body=body,
        authorization=authorization,
        x_role_id=x_role_id,
    ).parsed


async def asyncio_detailed(
    post_id: str,
    *,
    client: AuthenticatedClient | Client,
    body: AccountBlogPostUpdate,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> Response[BlogPostPublic | HTTPValidationError]:
    """Update Post

     Change your draft, or draft a revision of your published post.

    A change takes a submitted post or revision back to draft: submit it
    again. Readers see a revision only once staff publish it.

    Args:
        post_id (str):
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):
        body (AccountBlogPostUpdate): Changes an account makes to its own draft. Omitted fields
            are kept.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[BlogPostPublic | HTTPValidationError]
    """

    kwargs = _get_kwargs(
        post_id=post_id,
        body=body,
        authorization=authorization,
        x_role_id=x_role_id,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    post_id: str,
    *,
    client: AuthenticatedClient | Client,
    body: AccountBlogPostUpdate,
    authorization: None | str | Unset = UNSET,
    x_role_id: None | str | Unset = UNSET,
) -> BlogPostPublic | HTTPValidationError | None:
    """Update Post

     Change your draft, or draft a revision of your published post.

    A change takes a submitted post or revision back to draft: submit it
    again. Readers see a revision only once staff publish it.

    Args:
        post_id (str):
        authorization (None | str | Unset):
        x_role_id (None | str | Unset):
        body (AccountBlogPostUpdate): Changes an account makes to its own draft. Omitted fields
            are kept.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        BlogPostPublic | HTTPValidationError
    """

    return (
        await asyncio_detailed(
            post_id=post_id,
            client=client,
            body=body,
            authorization=authorization,
            x_role_id=x_role_id,
        )
    ).parsed
