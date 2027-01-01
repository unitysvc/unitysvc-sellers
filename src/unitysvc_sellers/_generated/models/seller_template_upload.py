from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, TypeVar, cast
from uuid import UUID

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

if TYPE_CHECKING:
    from ..models.seller_template_upload_seller_template_upload_constants import (
        SellerTemplateUploadSellerTemplateUploadConstants,
    )
    from ..models.seller_template_upload_seller_template_upload_parameter_schema import (
        SellerTemplateUploadSellerTemplateUploadParameterSchema,
    )


T = TypeVar("T", bound="SellerTemplateUpload")


@_attrs_define
class SellerTemplateUpload:
    """A seller's template. The first five fields after ``name`` are its
    content: changed content is a new version with a new id.

    """

    name: str
    offering_template: str
    listing_template: str
    provider_template: str
    parameter_schema: SellerTemplateUploadSellerTemplateUploadParameterSchema
    constants: SellerTemplateUploadSellerTemplateUploadConstants | Unset = UNSET
    template_id: None | Unset | UUID = UNSET
    """ The id recorded in the local template_id.json. """
    display_name: None | str | Unset = UNSET
    description: None | str | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)

    def to_dict(self) -> dict[str, Any]:
        name = self.name

        offering_template = self.offering_template

        listing_template = self.listing_template

        provider_template = self.provider_template

        parameter_schema = self.parameter_schema.to_dict()

        constants: dict[str, Any] | Unset = UNSET
        if not isinstance(self.constants, Unset):
            constants = self.constants.to_dict()

        template_id: None | str | Unset
        if isinstance(self.template_id, Unset):
            template_id = UNSET
        elif isinstance(self.template_id, UUID):
            template_id = str(self.template_id)
        else:
            template_id = self.template_id

        display_name: None | str | Unset
        if isinstance(self.display_name, Unset):
            display_name = UNSET
        else:
            display_name = self.display_name

        description: None | str | Unset
        if isinstance(self.description, Unset):
            description = UNSET
        else:
            description = self.description

        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update(
            {
                "name": name,
                "offering_template": offering_template,
                "listing_template": listing_template,
                "provider_template": provider_template,
                "parameter_schema": parameter_schema,
            }
        )
        if constants is not UNSET:
            field_dict["constants"] = constants
        if template_id is not UNSET:
            field_dict["template_id"] = template_id
        if display_name is not UNSET:
            field_dict["display_name"] = display_name
        if description is not UNSET:
            field_dict["description"] = description

        return field_dict

    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.seller_template_upload_seller_template_upload_constants import (
            SellerTemplateUploadSellerTemplateUploadConstants,
        )
        from ..models.seller_template_upload_seller_template_upload_parameter_schema import (
            SellerTemplateUploadSellerTemplateUploadParameterSchema,
        )

        d = dict(src_dict)
        name = d.pop("name")

        offering_template = d.pop("offering_template")

        listing_template = d.pop("listing_template")

        provider_template = d.pop("provider_template")

        parameter_schema = SellerTemplateUploadSellerTemplateUploadParameterSchema.from_dict(d.pop("parameter_schema"))

        _constants = d.pop("constants", UNSET)
        constants: SellerTemplateUploadSellerTemplateUploadConstants | Unset
        if isinstance(_constants, Unset):
            constants = UNSET
        else:
            constants = SellerTemplateUploadSellerTemplateUploadConstants.from_dict(_constants)

        def _parse_template_id(data: object) -> None | Unset | UUID:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, str):
                    raise TypeError()
                template_id_type_0 = UUID(data)

                return template_id_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(None | Unset | UUID, data)

        template_id = _parse_template_id(d.pop("template_id", UNSET))

        def _parse_display_name(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        display_name = _parse_display_name(d.pop("display_name", UNSET))

        def _parse_description(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        description = _parse_description(d.pop("description", UNSET))

        seller_template_upload = cls(
            name=name,
            offering_template=offering_template,
            listing_template=listing_template,
            provider_template=provider_template,
            parameter_schema=parameter_schema,
            constants=constants,
            template_id=template_id,
            display_name=display_name,
            description=description,
        )

        seller_template_upload.additional_properties = d
        return seller_template_upload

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
