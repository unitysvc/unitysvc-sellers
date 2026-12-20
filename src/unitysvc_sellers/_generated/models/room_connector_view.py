from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, cast
from uuid import UUID

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

T = TypeVar("T", bound="RoomConnectorView")


@_attrs_define
class RoomConnectorView:
    """One named connector (#2896): its ``notify``, ``email`` and ``post``
    services, null for off. A channel's own name (``notify``, ``email``,
    ``post``) is the account's Me service.

    """

    id: UUID
    name: str
    member_name: None | str | Unset = UNSET
    """ Whose connector this is, for one that names a member of the account: its notify and email mean theirs
    (unitysvc#3233); null for one the account shares """
    user_id: None | Unset | UUID = UNSET
    """ That member; null for a shared connector, and for a member who has left """
    unreachable: None | str | Unset = UNSET
    """ Why a member's connector sends nowhere now; null when it does """
    can_change: bool | Unset = False
    """ Whether the caller may change it: an editor any, anybody else their own (its notify and email, on or off)
    """
    can_remove: bool | Unset = False
    notify: None | str | Unset = UNSET
    email: None | str | Unset = UNSET
    post: None | str | Unset = UNSET
    """ The service a sender's posts through this connector are converted by (unitysvc#2918); null = the msg format
    as posted """
    inbound_url: None | str | Unset = UNSET
    """ Where a sender that sets no headers posts through ``post``: ``<gateway>/webhook/<KEY>/<service>/<connector
    id>``, built from the paying customer's inbound key for that service when the response is made (never stored).
    Only for callers who may edit the delivery, in a browser session. It contains the key: keep it secret. """
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)

    def to_dict(self) -> dict[str, Any]:
        id = str(self.id)

        name = self.name

        member_name: None | str | Unset
        if isinstance(self.member_name, Unset):
            member_name = UNSET
        else:
            member_name = self.member_name

        user_id: None | str | Unset
        if isinstance(self.user_id, Unset):
            user_id = UNSET
        elif isinstance(self.user_id, UUID):
            user_id = str(self.user_id)
        else:
            user_id = self.user_id

        unreachable: None | str | Unset
        if isinstance(self.unreachable, Unset):
            unreachable = UNSET
        else:
            unreachable = self.unreachable

        can_change = self.can_change

        can_remove = self.can_remove

        notify: None | str | Unset
        if isinstance(self.notify, Unset):
            notify = UNSET
        else:
            notify = self.notify

        email: None | str | Unset
        if isinstance(self.email, Unset):
            email = UNSET
        else:
            email = self.email

        post: None | str | Unset
        if isinstance(self.post, Unset):
            post = UNSET
        else:
            post = self.post

        inbound_url: None | str | Unset
        if isinstance(self.inbound_url, Unset):
            inbound_url = UNSET
        else:
            inbound_url = self.inbound_url

        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update(
            {
                "id": id,
                "name": name,
            }
        )
        if member_name is not UNSET:
            field_dict["member_name"] = member_name
        if user_id is not UNSET:
            field_dict["user_id"] = user_id
        if unreachable is not UNSET:
            field_dict["unreachable"] = unreachable
        if can_change is not UNSET:
            field_dict["can_change"] = can_change
        if can_remove is not UNSET:
            field_dict["can_remove"] = can_remove
        if notify is not UNSET:
            field_dict["notify"] = notify
        if email is not UNSET:
            field_dict["email"] = email
        if post is not UNSET:
            field_dict["post"] = post
        if inbound_url is not UNSET:
            field_dict["inbound_url"] = inbound_url

        return field_dict

    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        id = UUID(d.pop("id"))

        name = d.pop("name")

        def _parse_member_name(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        member_name = _parse_member_name(d.pop("member_name", UNSET))

        def _parse_user_id(data: object) -> None | Unset | UUID:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, str):
                    raise TypeError()
                user_id_type_0 = UUID(data)

                return user_id_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(None | Unset | UUID, data)

        user_id = _parse_user_id(d.pop("user_id", UNSET))

        def _parse_unreachable(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        unreachable = _parse_unreachable(d.pop("unreachable", UNSET))

        can_change = d.pop("can_change", UNSET)

        can_remove = d.pop("can_remove", UNSET)

        def _parse_notify(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        notify = _parse_notify(d.pop("notify", UNSET))

        def _parse_email(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        email = _parse_email(d.pop("email", UNSET))

        def _parse_post(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        post = _parse_post(d.pop("post", UNSET))

        def _parse_inbound_url(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        inbound_url = _parse_inbound_url(d.pop("inbound_url", UNSET))

        room_connector_view = cls(
            id=id,
            name=name,
            member_name=member_name,
            user_id=user_id,
            unreachable=unreachable,
            can_change=can_change,
            can_remove=can_remove,
            notify=notify,
            email=email,
            post=post,
            inbound_url=inbound_url,
        )

        room_connector_view.additional_properties = d
        return room_connector_view

    @property
    def additional_keys(self) -> list[str]:
        return list(self.additional_properties.keys())

    def __getitem__(self, key: str) -> Any:
        return self.additional_properties[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self.additional_properties[key] = value

    def __delitem__(self, key: str) -> None:
        del self.additional_properties[key]

    def __contains__(self, key: str) -> bool:
        return key in self.additional_properties
