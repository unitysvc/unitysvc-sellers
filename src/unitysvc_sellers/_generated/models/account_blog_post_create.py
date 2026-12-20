from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, cast

from attrs import define as _attrs_define

from ..types import UNSET, Unset

T = TypeVar("T", bound="AccountBlogPostCreate")


@_attrs_define
class AccountBlogPostCreate:
    """A post an account submits. It is always created as a draft, under the
    account's own name; only staff publish it or a later revision of it.

    """

    title: str
    slug: str
    """ Lowercase letters, digits and hyphens. Cannot be changed later. """
    content: str
    """ Markdown. Raw HTML is not shown. """
    excerpt: None | str | Unset = UNSET
    tags: list[str] | None | Unset = UNSET
    banner: None | str | Unset = UNSET
    """ Cover image: an http(s) URL, or the ${UNITYSVC_S3_BASE_URL}/<key> placeholder of an uploaded file. """

    def to_dict(self) -> dict[str, Any]:
        title = self.title

        slug = self.slug

        content = self.content

        excerpt: None | str | Unset
        if isinstance(self.excerpt, Unset):
            excerpt = UNSET
        else:
            excerpt = self.excerpt

        tags: list[str] | None | Unset
        if isinstance(self.tags, Unset):
            tags = UNSET
        elif isinstance(self.tags, list):
            tags = self.tags

        else:
            tags = self.tags

        banner: None | str | Unset
        if isinstance(self.banner, Unset):
            banner = UNSET
        else:
            banner = self.banner

        field_dict: dict[str, Any] = {}

        field_dict.update(
            {
                "title": title,
                "slug": slug,
                "content": content,
            }
        )
        if excerpt is not UNSET:
            field_dict["excerpt"] = excerpt
        if tags is not UNSET:
            field_dict["tags"] = tags
        if banner is not UNSET:
            field_dict["banner"] = banner

        return field_dict

    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        title = d.pop("title")

        slug = d.pop("slug")

        content = d.pop("content")

        def _parse_excerpt(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        excerpt = _parse_excerpt(d.pop("excerpt", UNSET))

        def _parse_tags(data: object) -> list[str] | None | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, list):
                    raise TypeError()
                tags_type_0 = cast(list[str], data)

                return tags_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(list[str] | None | Unset, data)

        tags = _parse_tags(d.pop("tags", UNSET))

        def _parse_banner(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        banner = _parse_banner(d.pop("banner", UNSET))

        account_blog_post_create = cls(
            title=title,
            slug=slug,
            content=content,
            excerpt=excerpt,
            tags=tags,
            banner=banner,
        )

        return account_blog_post_create
