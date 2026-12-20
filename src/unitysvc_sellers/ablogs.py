"""Async counterpart of :mod:`unitysvc_sellers.blogs`."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from uuid import UUID

from ._generated.types import UNSET
from ._http import unwrap

if TYPE_CHECKING:
    from ._generated.client import AuthenticatedClient
    from ._generated.models.blog_post_public import BlogPostPublic
    from ._generated.models.blog_posts_public import BlogPostsPublic


class AsyncBlogs:
    """Operations on your account's blog posts."""

    def __init__(self, client: AuthenticatedClient) -> None:
        self._client = client

    async def list(
        self, *, status: str | None = None, slug: str | None = None, skip: int = 0, limit: int = 20
    ) -> BlogPostsPublic:
        """List your posts. ``status="pending"`` includes submitted revisions."""
        from ._generated.api.seller_blog import seller_blog_list_posts

        return unwrap(
            await seller_blog_list_posts.asyncio_detailed(
                client=self._client,
                status=UNSET if status is None else status,  # type: ignore[arg-type]
                slug=UNSET if slug is None else slug,
                skip=skip,
                limit=limit,
            )
        )

    async def get(self, post_id: str | UUID, *, preview: bool = False) -> BlogPostPublic:
        """Get one post by id. ``preview`` shows its unpublished revision."""
        from ._generated.api.seller_blog import seller_blog_get_post

        return unwrap(await seller_blog_get_post.asyncio_detailed(str(post_id), client=self._client, preview=preview))

    async def create(self, body: dict[str, Any]) -> BlogPostPublic:
        """Create a draft from ``title``, ``slug``, ``content`` and optionally
        ``excerpt``, ``tags`` and ``banner``."""
        from ._generated.api.seller_blog import seller_blog_create_post
        from ._generated.models.account_blog_post_create import AccountBlogPostCreate

        return unwrap(
            await seller_blog_create_post.asyncio_detailed(
                client=self._client, body=AccountBlogPostCreate.from_dict(body)
            )
        )

    async def update(self, post_id: str | UUID, body: dict[str, Any]) -> BlogPostPublic:
        """Change a draft, or draft a revision of a published post. The slug
        cannot be changed, and a change returns a submitted post to draft."""
        from ._generated.api.seller_blog import seller_blog_update_post
        from ._generated.models.account_blog_post_update import AccountBlogPostUpdate

        return unwrap(
            await seller_blog_update_post.asyncio_detailed(
                str(post_id), client=self._client, body=AccountBlogPostUpdate.from_dict(body)
            )
        )

    async def submit(self, post_id: str | UUID) -> BlogPostPublic:
        """Submit a draft, or a draft revision, for staff to publish."""
        from ._generated.api.seller_blog import seller_blog_submit_post

        return unwrap(await seller_blog_submit_post.asyncio_detailed(str(post_id), client=self._client))

    async def delete(self, post_id: str | UUID) -> None:
        """Delete a post that has not been published."""
        from ._generated.api.seller_blog import seller_blog_delete_post

        unwrap(await seller_blog_delete_post.asyncio_detailed(str(post_id), client=self._client))
