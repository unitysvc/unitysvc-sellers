"""The backend's publish rules that ``usvc seller specs validate`` does not check.

Each rule mirrors one in ``unitysvc/backend/app``, so that a documented example
is not refused on upload or on submit. Rules that need platform data (the size
table and its costs, the seller's tier and type) are not checked here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from unitysvc_core.base_cost import base_cost_positions
from unitysvc_core.models.pricing import (
    EQUIVALENCE_GROUPS,
    BaseCostPriceData,
    ChannelPriceData,
    UsageData,
    validate_pricing,
)
from unitysvc_core.utils import load_data_file

from unitysvc_sellers.specs_layout import REQUIRED_KINDS, find_service_folders, resolve_specs_root

_ENDPOINT_FIELDS = ("base_url", "host", "bucket", "s3_endpoint")
# One hour and one month of running, as ``core/compute_cost.py`` PRICE_HORIZONS_HOURS.
_HORIZONS_HOURS = (
    1,
    int(EQUIVALENCE_GROUPS["time"]["one_month"] / EQUIVALENCE_GROUPS["time"]["one_hour"]),
)


def publish_errors(specs_root: Path) -> list[str]:
    """Why the backend would refuse the service folders under ``specs_root``.

    ``specs_root`` is a repo root or its ``specs/`` directory. Param files that
    have no rendered service folder are not checked.
    """
    root = resolve_specs_root(specs_root)
    errors: list[str] = []
    for folder in find_service_folders(root):
        name = folder.relative_to(root).as_posix()
        try:
            found = _folder_errors(folder)
        except (AttributeError, TypeError) as exc:
            # A value of the wrong shape, e.g. a channel that is not a table.
            found = [f"malformed spec, run `specs validate`: {exc}"]
        errors.extend(f"{name}: {error}" for error in found)
    return errors


def _folder_errors(folder: Path) -> list[str]:
    data: dict[str, dict[str, Any]] = {}
    for kind in REQUIRED_KINDS:
        paths = [p for p in (folder / f"{kind}.json", folder / f"{kind}.toml") if p.is_file()]
        if len(paths) != 1:
            return [f"expected one {kind} file, found {len(paths)}"]
        try:
            data[kind], _ = load_data_file(paths[0])
        except Exception as exc:  # noqa: BLE001 - report it, don't stop the run
            return [f"cannot load the {kind} file: {exc}"]
    offering, listing = data["offering"], data["listing"]

    # workers/ingest_tasks/service.py, ingest_service. An omitted status is draft.
    errors = [
        f"{kind} status is 'draft'; set it to 'ready'"
        for kind in REQUIRED_KINDS
        if data[kind].get("status", "draft") == "draft"
    ]
    # Only the price floor exempts a deprecated service. The rest still apply: the
    # backend runs ``validate_service`` after every upload that keeps a service.
    deprecated = any(data[kind].get("status") == "deprecated" for kind in REQUIRED_KINDS)

    # An offering with no channel is an external app: `validate` checks those.
    channels = offering.get("upstream_access_config") or {}
    if channels:
        errors.extend(_channel_errors(channels, offering, listing))
        if not deprecated:
            errors.extend(_container_price_errors(channels, listing))
    errors.extend(_list_price_channel_errors(channels, listing))
    return errors


def _channel_errors(channels: dict[str, Any], offering: dict[str, Any], listing: dict[str, Any]) -> list[str]:
    """``crud/service.py`` ``_validate_channel_tests``, and the upload's test requirement."""
    active = {name: c for name, c in channels.items() if c.get("is_active") is not False}
    containers = [n for n, c in active.items() if c.get("access_method") == "container"]
    grants_only = [n for n, c in active.items() if n not in containers and _is_grants_only(c)]
    gateway = [n for n in active if n not in containers and n not in grants_only]
    if containers and (gateway or grants_only):
        return ["a container channel cannot be combined with other channels"]

    # crud/service_listing.py, validate_listing (and the upload's own check): the
    # listing's active documents must include a connectivity test. A skipped one
    # counts. `validate` exempts a container-only service and ignores is_active.
    if not any(_is_connectivity_test(d) and _is_active(d) for d in _documents(listing)):
        return ["the listing needs an active connectivity_test document"]

    if listing.get("user_access_interfaces"):
        return []
    if gateway:
        names = ", ".join(repr(n) for n in gateway)
        return [f"channel(s) {names} go through the gateway and need user_access_interfaces"]
    if not containers and not grants_only:
        return ["a service with channels but no active one needs user_access_interfaces"]

    tests = [
        d
        for d in [*_documents(listing), *_documents(offering)]
        if _is_connectivity_test(d) and _is_active(d) and not _is_skipped(d)
    ]
    # A test that names no channel covers them all.
    scopes = [(d.get("meta") or {}).get("channels") for d in tests]
    return [
        f"channel {name!r} has no connectivity test that runs for it"
        for name in [*grants_only, *containers]
        if not any(not scope or name in scope for scope in scopes)
    ]


def _container_price_errors(channels: dict[str, Any], listing: dict[str, Any]) -> list[str]:
    """``core/compute_cost.py`` ``check_container_offering``, as far as it goes without sizes.

    A container channel's price per hour must cover its size's cost. The costs are
    platform data, but a price that earns nothing for running time covers none.
    """
    return [
        f"container channel {name!r} needs a list_price that earns something for running time"
        for name, c in channels.items()
        if c.get("access_method") == "container"
        and c.get("resources")
        and not _may_cover_cost(listing.get("list_price"), name)
    ]


def _may_cover_cost(price: Any, channel: str) -> bool:
    """False when ``price`` is certainly below any cost on ``channel``."""
    if not price:
        return False
    try:
        selected = validate_pricing(price)
        while isinstance(selected, ChannelPriceData):
            price = selected.channels.get(channel, selected.channels[selected.default])
            selected = validate_pricing(price)
        # A bare base_cost is the cost itself. One inside a composite needs the
        # size table to evaluate, so it is not judged here.
        if isinstance(selected, BaseCostPriceData) or base_cost_positions(price):
            return True
        return all(
            selected.calculate_cost(UsageData(one_minute=60 * hours), channel=channel) > 0 for hours in _HORIZONS_HOURS
        )
    except ValueError:
        # A price that cannot be computed from running time alone (per step, per
        # image): the backend's computation fails the same way and refuses it.
        return False


def _list_price_channel_errors(channels: dict[str, Any], listing: dict[str, Any]) -> list[str]:
    """``crud/service.py`` ``_validate_list_price_channels``."""
    price = listing.get("list_price")
    if not channels or not isinstance(price, dict) or price.get("type") != "channel":
        return []
    priced = set(price.get("channels") or {})
    if isinstance(price.get("default"), str):
        priced.add(price["default"])
    unknown = sorted(priced - set(channels))
    if not unknown:
        return []
    return [f"list_price names channel(s) {unknown} that the offering does not declare"]


def _is_grants_only(channel: dict[str, Any]) -> bool:
    """A ``me_bound`` channel with no endpoint (``core/channel_classification.py``)."""
    if not channel.get("customer_access_requests"):
        return False
    servers = channel.get("servers")
    sources = [channel, *(servers if isinstance(servers, list) else [])]
    return not any(
        isinstance(source.get(field), str) and source[field].strip()
        for source in sources
        if isinstance(source, dict)
        for field in _ENDPOINT_FIELDS
    )


def _documents(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [d for d in (data.get("documents") or {}).values() if isinstance(d, dict)]


def _is_connectivity_test(document: dict[str, Any]) -> bool:
    return document.get("category") == "connectivity_test"


def _is_active(document: dict[str, Any]) -> bool:
    return document.get("is_active") is not False


def _is_skipped(document: dict[str, Any]) -> bool:
    test = (document.get("meta") or {}).get("test")
    return isinstance(test, dict) and test.get("status") == "skip"
