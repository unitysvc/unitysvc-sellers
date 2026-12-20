from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, TypeVar

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

if TYPE_CHECKING:
    from ..models.room_connector_view import RoomConnectorView
    from ..models.room_team_member import RoomTeamMember


T = TypeVar("T", bound="RoomDelivery")


@_attrs_define
class RoomDelivery:
    """How the room reaches the calling account: its connectors, shared ones
    first, each with a service or null (off) for each channel. A post that names no connector came in through
    none: it goes out through every connector.

    """

    connectors: list[RoomConnectorView]
    can_edit: bool
    members: list[RoomTeamMember] | Unset = UNSET
    """ The account's members, to watch for; empty for an API key """
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)

    def to_dict(self) -> dict[str, Any]:
        connectors = []
        for connectors_item_data in self.connectors:
            connectors_item = connectors_item_data.to_dict()
            connectors.append(connectors_item)

        can_edit = self.can_edit

        members: list[dict[str, Any]] | Unset = UNSET
        if not isinstance(self.members, Unset):
            members = []
            for members_item_data in self.members:
                members_item = members_item_data.to_dict()
                members.append(members_item)

        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update(
            {
                "connectors": connectors,
                "can_edit": can_edit,
            }
        )
        if members is not UNSET:
            field_dict["members"] = members

        return field_dict

    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.room_connector_view import RoomConnectorView
        from ..models.room_team_member import RoomTeamMember

        d = dict(src_dict)
        connectors = []
        _connectors = d.pop("connectors")
        for connectors_item_data in _connectors:
            connectors_item = RoomConnectorView.from_dict(connectors_item_data)

            connectors.append(connectors_item)

        can_edit = d.pop("can_edit")

        _members = d.pop("members", UNSET)
        members: list[RoomTeamMember] | Unset = UNSET
        if _members is not UNSET:
            members = []
            for members_item_data in _members:
                members_item = RoomTeamMember.from_dict(members_item_data)

                members.append(members_item)

        room_delivery = cls(
            connectors=connectors,
            can_edit=can_edit,
            members=members,
        )

        room_delivery.additional_properties = d
        return room_delivery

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
