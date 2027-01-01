from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, TypeVar, cast
from uuid import UUID

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..models.service_type_enum import ServiceTypeEnum, check_service_type_enum
from ..models.template_status_enum import TemplateStatusEnum, check_template_status_enum
from ..types import UNSET, Unset

if TYPE_CHECKING:
    from ..models.service_template_detail_constants_type_0 import ServiceTemplateDetailConstantsType0
    from ..models.service_template_detail_parameter_ui_schema_type_0 import ServiceTemplateDetailParameterUiSchemaType0
    from ..models.service_template_detail_service_template_summary_parameter_schema import (
        ServiceTemplateDetailServiceTemplateSummaryParameterSchema,
    )


T = TypeVar("T", bound="ServiceTemplateDetail")


@_attrs_define
class ServiceTemplateDetail:
    """One template; the last four fields are set for its owner only."""

    id: UUID
    name: str
    version: str
    display_name: str
    service_type: ServiceTypeEnum
    """ Broad service category — defines the access pattern and protocol.

    Optional on an offering: a service that fits none leaves it out, and
    describes what it does with capabilities and tags.

    AI modalities (vision, tools, rerank, etc.) are tracked via the
    `capabilities` list on ServiceOffering, not service_type. """
    status: TemplateStatusEnum
    """ Lifecycle status of an admin-owned ServiceTemplate.

    Invariant: at most one ``active`` version per template ``name`` — the one
    sellers bind new forms to. Publishing a new ``active`` version
    auto-deprecates the prior active one. Deprecated templates can no longer
    generate net-new services, but services already built from them can still
    be revised against their pinned version. """
    parameter_schema: ServiceTemplateDetailServiceTemplateSummaryParameterSchema
    description: None | str | Unset = UNSET
    account_name: None | str | Unset = UNSET
    owned: bool | Unset = False
    parameter_ui_schema: None | ServiceTemplateDetailParameterUiSchemaType0 | Unset = UNSET
    offering_template: None | str | Unset = UNSET
    listing_template: None | str | Unset = UNSET
    provider_template: None | str | Unset = UNSET
    constants: None | ServiceTemplateDetailConstantsType0 | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)

    def to_dict(self) -> dict[str, Any]:
        from ..models.service_template_detail_constants_type_0 import ServiceTemplateDetailConstantsType0
        from ..models.service_template_detail_parameter_ui_schema_type_0 import (
            ServiceTemplateDetailParameterUiSchemaType0,
        )

        id = str(self.id)

        name = self.name

        version = self.version

        display_name = self.display_name

        service_type: str = self.service_type

        status: str = self.status

        parameter_schema = self.parameter_schema.to_dict()

        description: None | str | Unset
        if isinstance(self.description, Unset):
            description = UNSET
        else:
            description = self.description

        account_name: None | str | Unset
        if isinstance(self.account_name, Unset):
            account_name = UNSET
        else:
            account_name = self.account_name

        owned = self.owned

        parameter_ui_schema: dict[str, Any] | None | Unset
        if isinstance(self.parameter_ui_schema, Unset):
            parameter_ui_schema = UNSET
        elif isinstance(self.parameter_ui_schema, ServiceTemplateDetailParameterUiSchemaType0):
            parameter_ui_schema = self.parameter_ui_schema.to_dict()
        else:
            parameter_ui_schema = self.parameter_ui_schema

        offering_template: None | str | Unset
        if isinstance(self.offering_template, Unset):
            offering_template = UNSET
        else:
            offering_template = self.offering_template

        listing_template: None | str | Unset
        if isinstance(self.listing_template, Unset):
            listing_template = UNSET
        else:
            listing_template = self.listing_template

        provider_template: None | str | Unset
        if isinstance(self.provider_template, Unset):
            provider_template = UNSET
        else:
            provider_template = self.provider_template

        constants: dict[str, Any] | None | Unset
        if isinstance(self.constants, Unset):
            constants = UNSET
        elif isinstance(self.constants, ServiceTemplateDetailConstantsType0):
            constants = self.constants.to_dict()
        else:
            constants = self.constants

        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update(
            {
                "id": id,
                "name": name,
                "version": version,
                "display_name": display_name,
                "service_type": service_type,
                "status": status,
                "parameter_schema": parameter_schema,
            }
        )
        if description is not UNSET:
            field_dict["description"] = description
        if account_name is not UNSET:
            field_dict["account_name"] = account_name
        if owned is not UNSET:
            field_dict["owned"] = owned
        if parameter_ui_schema is not UNSET:
            field_dict["parameter_ui_schema"] = parameter_ui_schema
        if offering_template is not UNSET:
            field_dict["offering_template"] = offering_template
        if listing_template is not UNSET:
            field_dict["listing_template"] = listing_template
        if provider_template is not UNSET:
            field_dict["provider_template"] = provider_template
        if constants is not UNSET:
            field_dict["constants"] = constants

        return field_dict

    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.service_template_detail_constants_type_0 import ServiceTemplateDetailConstantsType0
        from ..models.service_template_detail_parameter_ui_schema_type_0 import (
            ServiceTemplateDetailParameterUiSchemaType0,
        )
        from ..models.service_template_detail_service_template_summary_parameter_schema import (
            ServiceTemplateDetailServiceTemplateSummaryParameterSchema,
        )

        d = dict(src_dict)
        id = UUID(d.pop("id"))

        name = d.pop("name")

        version = d.pop("version")

        display_name = d.pop("display_name")

        service_type = check_service_type_enum(d.pop("service_type"))

        status = check_template_status_enum(d.pop("status"))

        parameter_schema = ServiceTemplateDetailServiceTemplateSummaryParameterSchema.from_dict(
            d.pop("parameter_schema")
        )

        def _parse_description(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        description = _parse_description(d.pop("description", UNSET))

        def _parse_account_name(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        account_name = _parse_account_name(d.pop("account_name", UNSET))

        owned = d.pop("owned", UNSET)

        def _parse_parameter_ui_schema(data: object) -> None | ServiceTemplateDetailParameterUiSchemaType0 | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, dict):
                    raise TypeError()
                parameter_ui_schema_type_0 = ServiceTemplateDetailParameterUiSchemaType0.from_dict(data)

                return parameter_ui_schema_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(None | ServiceTemplateDetailParameterUiSchemaType0 | Unset, data)

        parameter_ui_schema = _parse_parameter_ui_schema(d.pop("parameter_ui_schema", UNSET))

        def _parse_offering_template(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        offering_template = _parse_offering_template(d.pop("offering_template", UNSET))

        def _parse_listing_template(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        listing_template = _parse_listing_template(d.pop("listing_template", UNSET))

        def _parse_provider_template(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        provider_template = _parse_provider_template(d.pop("provider_template", UNSET))

        def _parse_constants(data: object) -> None | ServiceTemplateDetailConstantsType0 | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, dict):
                    raise TypeError()
                constants_type_0 = ServiceTemplateDetailConstantsType0.from_dict(data)

                return constants_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(None | ServiceTemplateDetailConstantsType0 | Unset, data)

        constants = _parse_constants(d.pop("constants", UNSET))

        service_template_detail = cls(
            id=id,
            name=name,
            version=version,
            display_name=display_name,
            service_type=service_type,
            status=status,
            parameter_schema=parameter_schema,
            description=description,
            account_name=account_name,
            owned=owned,
            parameter_ui_schema=parameter_ui_schema,
            offering_template=offering_template,
            listing_template=listing_template,
            provider_template=provider_template,
            constants=constants,
        )

        service_template_detail.additional_properties = d
        return service_template_detail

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
