from __future__ import annotations

from collections.abc import Mapping
from io import BytesIO
from typing import Any, TypeVar, cast

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from .. import types
from ..types import UNSET, File, Unset

T = TypeVar("T", bound="BodyServicesUploadSpecs")


@_attrs_define
class BodyServicesUploadSpecs:
    specs: File
    """ ZIP of one service's spec files """
    service_status: None | str | Unset = UNSET
    """ The service.json contents, as JSON """
    auto_submit: bool | Unset = False
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)

    def to_dict(self) -> dict[str, Any]:
        specs = self.specs.to_tuple()

        service_status: None | str | Unset
        if isinstance(self.service_status, Unset):
            service_status = UNSET
        else:
            service_status = self.service_status

        auto_submit = self.auto_submit

        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update(
            {
                "specs": specs,
            }
        )
        if service_status is not UNSET:
            field_dict["service_status"] = service_status
        if auto_submit is not UNSET:
            field_dict["auto_submit"] = auto_submit

        return field_dict

    def to_multipart(self) -> types.RequestFiles:
        files: types.RequestFiles = []

        files.append(("specs", self.specs.to_tuple()))

        if not isinstance(self.service_status, Unset):
            if isinstance(self.service_status, str):
                files.append(("service_status", (None, str(self.service_status).encode(), "text/plain")))
            else:
                files.append(("service_status", (None, str(self.service_status).encode(), "text/plain")))

        if not isinstance(self.auto_submit, Unset):
            files.append(("auto_submit", (None, str(self.auto_submit).encode(), "text/plain")))

        for prop_name, prop in self.additional_properties.items():
            files.append((prop_name, (None, str(prop).encode(), "text/plain")))

        return files

    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        specs = File(payload=BytesIO(d.pop("specs")))

        def _parse_service_status(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        service_status = _parse_service_status(d.pop("service_status", UNSET))

        auto_submit = d.pop("auto_submit", UNSET)

        body_services_upload_specs = cls(
            specs=specs,
            service_status=service_status,
            auto_submit=auto_submit,
        )

        body_services_upload_specs.additional_properties = d
        return body_services_upload_specs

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
