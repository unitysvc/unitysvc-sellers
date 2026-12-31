from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar
from uuid import UUID

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..models.template_status_enum import TemplateStatusEnum, check_template_status_enum

T = TypeVar("T", bound="SellerTemplateUploadResponse")


@_attrs_define
class SellerTemplateUploadResponse:
    template_id: UUID
    name: str
    version: str
    status: TemplateStatusEnum
    """ Lifecycle status of an admin-owned ServiceTemplate.

    Invariant: at most one ``active`` version per template ``name`` — the one
    sellers bind new forms to. Publishing a new ``active`` version
    auto-deprecates the prior active one. Deprecated templates can no longer
    generate net-new services, but services already built from them can still
    be revised against their pinned version. """
    created: bool
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)

    def to_dict(self) -> dict[str, Any]:
        template_id = str(self.template_id)

        name = self.name

        version = self.version

        status: str = self.status

        created = self.created

        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update(
            {
                "template_id": template_id,
                "name": name,
                "version": version,
                "status": status,
                "created": created,
            }
        )

        return field_dict

    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        template_id = UUID(d.pop("template_id"))

        name = d.pop("name")

        version = d.pop("version")

        status = check_template_status_enum(d.pop("status"))

        created = d.pop("created")

        seller_template_upload_response = cls(
            template_id=template_id,
            name=name,
            version=version,
            status=status,
            created=created,
        )

        seller_template_upload_response.additional_properties = d
        return seller_template_upload_response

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
