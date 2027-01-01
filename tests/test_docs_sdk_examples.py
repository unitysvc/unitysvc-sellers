"""The SDK guide's examples run against a mocked API.

respx refuses any request that has no route, and fails a route that is never
called, so each test names exactly the requests its example makes. Payloads are
built from the generated models, so they keep the API's shape.
"""

import asyncio
import inspect
import json
import re
import runpy
import shutil
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
import respx

from unitysvc_sellers import AsyncClient, Client
from unitysvc_sellers._generated import models as m

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "docs" / "sdk-examples"
GUIDE = ROOT / "docs" / "sdk" / "guide.md"

API = "https://seller.test/v1"
GATEWAY = "https://gateway.test"
NOW = datetime(2026, 1, 1, tzinfo=UTC)
ID = uuid4()


@pytest.fixture
def api():
    with respx.mock(base_url=API) as router:
        yield router


def run(name: str, **settings: object) -> None:
    """Call the example's ``main`` with a client of the kind it asks for, and ``settings`` over its constants."""
    main = runpy.run_path(str(EXAMPLES / f"{name}.py"))["main"]
    main.__globals__.update(settings)
    if not inspect.iscoroutinefunction(main):
        with Client(api_key="svcpass_test", base_url=API) as client:
            main(client)
        return

    async def go() -> None:
        async with AsyncClient(api_key="svcpass_test", base_url=API) as client:
            await main(client)

    asyncio.run(go())


def reply(model=None, status: int = 200) -> httpx.Response:
    return httpx.Response(status, json=model.to_dict()) if model else httpx.Response(status)


# -- payloads ----------------------------------------------------------------


def service(name="acme/chat-api", status="draft") -> m.ServicePublic:
    return m.ServicePublic(id=ID, seller_id=ID, offering_id=ID, listing_id=ID, name=name, status=status, created_at=NOW)


def service_page(*services, cursor=None) -> m.CursorPageServicePublic:
    return m.CursorPageServicePublic(data=list(services), next_cursor=cursor, has_more=cursor is not None)


def service_detail() -> m.ServiceDetailResponse:
    return m.ServiceDetailResponse(
        service_id=str(ID),
        service_name="acme/chat-api",
        status="active",
        documents=[m.ServiceDocumentItem(id=str(ID), title="Code example", category="code_example")],
        interfaces=[
            m.AccessInterfacePublic(
                id=ID,
                access_method="http",
                name="default",
                is_active=True,
                is_primary=True,
                sort_order=0,
                created_at="2026-01-01",
                base_url="https://api.example.com",
            )
        ],
    )


def group(display_name="SDK example") -> m.ServiceGroupPublic:
    return m.ServiceGroupPublic(
        id=ID,
        role_id=ID,
        owner_type="seller",
        name="sdk-example-group",
        display_name=display_name,
        status="private",
        created_at=NOW,
    )


def promotion() -> m.PriceRulePublic:
    return m.PriceRulePublic(
        id=ID,
        name="sdk-example-promotion",
        source="seller_code",
        code="SDK-EXAMPLE",
        status="draft",
        pricing=m.PriceRulePublicPriceRulePricingSpec(),
        created_by_id=ID,
        created_at=NOW,
        updated_at=NOW,
    )


def secret() -> m.SecretPublic:
    return m.SecretPublic(
        id=ID,
        name="SDK_EXAMPLE_KEY",
        owner_type="seller",
        role_id=None,
        owner_id=ID,
        sensitive=True,
        created_at=NOW,
        updated_at=NOW,
        last_used_at=None,
    )


def enrollment() -> m.CursorPageSellerEnrollmentPublic:
    row = m.SellerEnrollmentPublic(id=ID, service_id=ID, channel="default", code="abc", status="active", created_at=NOW)
    return m.CursorPageSellerEnrollmentPublic(data=[row], has_more=False)


def lease() -> m.EnrollmentKeyLease:
    return m.EnrollmentKeyLease(key_id=ID, apikey_identifier="svcpass_…", apikey="svcpass_leased", expires_at=NOW)


def task_done(api, task_id="task-1", **result) -> None:
    status = {"task_id": task_id, "status": "completed", "result": result or {"service_id": str(ID)}}
    api.get("/tasks/").respond(200, json={task_id: status})


# -- the examples ------------------------------------------------------------


def test_list_services(api, capsys):
    pages = [
        reply(service_page(service(), cursor="next")),
        reply(service_page(service("acme/other"))),
        reply(service_page(service(status="active"))),
    ]
    listing = api.get("/services").mock(side_effect=pages)
    api.get(f"/services/{ID}").mock(return_value=reply(service_detail()))
    run("list_services")
    assert listing.calls[1].request.url.params["cursor"] == "next"
    out = capsys.readouterr().out
    assert "acme/other" in out and "https://api.example.com" in out


def _diagnostic(status: str, fail_count: int) -> dict:
    row = {"document_id": str(ID), "document_title": "Connectivity", "status": status}
    return {
        "service_id": str(ID),
        "status": status,
        "success_count": 1 - fail_count,
        "fail_count": fail_count,
        "results": [row],
        "links": [{"name": "Docs", "url": "https://example.com", "ok": True}],
    }


@pytest.mark.parametrize("fail_count", [0, 1])
def test_submit(api, fail_count):
    # No PATCH route: the example must not change the status itself.
    api.get("/services").mock(return_value=reply(service_page(service("acme/chat-api-2"), service())))
    api.post(f"/services/{ID}/run-tests").mock(
        return_value=reply(m.RunTestsResponse(task_id="task-1", status="queued"), 202)
    )
    task_done(api, **_diagnostic("failure" if fail_count else "success", fail_count))
    if fail_count:  # no submit route: a submit would fail the test
        with pytest.raises(SystemExit):
            run("submit")
    else:
        submit = api.post(f"/services/{ID}/submit").mock(
            return_value=reply(m.ServiceUpdateResponse(id=str(ID), message="Service submitted for review"))
        )
        run("submit")
        assert submit.called


@pytest.fixture
def catalog(tmp_path, monkeypatch):
    shutil.copytree(ROOT / "docs" / "examples" / "external-listing" / "specs", tmp_path / "specs")
    for folder, data in (
        ("groups", {"name": "g", "display_name": "G"}),
        ("promotions", {"name": "p", "pricing": {"type": "expr", "expr": "customer_charge"}}),
    ):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "one.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_upload_catalog(api, catalog, capsys):
    api.post("/services/upload").mock(
        return_value=reply(m.ServiceUploadResponse(status="queued", message="", task_id="task-1"), 202)
    )
    task_done(api)
    api.put("/service-groups").mock(return_value=reply(group()))
    api.put("/promotions").mock(return_value=reply(promotion()))
    run("upload_catalog")
    out = capsys.readouterr().out
    assert "services:   1/1" in out and "groups:     1/1" in out and "promotions: 1/1" in out
    assert list(catalog.glob("specs/**/service.json"))


def test_groups(api):
    api.put("/service-groups").mock(return_value=reply(group()))
    api.get("/service-groups").mock(return_value=reply(m.CursorPageServiceGroupPublic(data=[group()], has_more=False)))
    api.patch(f"/service-groups/{ID}").mock(return_value=reply(group("renamed")))
    api.get(f"/service-groups/{ID}").mock(return_value=reply(group("renamed")))
    api.delete(f"/service-groups/{ID}").mock(return_value=reply(status=204))
    run("groups")


def test_promotions(api):
    api.put("/promotions").mock(return_value=reply(promotion()))
    api.get("/promotions").mock(return_value=reply(m.CursorPagePriceRulePublic(data=[promotion()], has_more=False)))
    api.patch(f"/promotions/{ID}").mock(return_value=reply(promotion()))
    api.get(f"/promotions/{ID}").mock(return_value=reply(promotion()))
    api.delete(f"/promotions/{ID}").mock(return_value=reply(status=204))
    run("promotions")


def test_secrets(api):
    one = "/secrets/SDK_EXAMPLE_KEY"
    api.put(one).mock(return_value=reply(secret()))
    api.get("/secrets/").mock(return_value=reply(m.SecretsPublic(data=[secret()], count=1)))
    api.get(one).mock(return_value=reply(secret()))
    api.delete(one).mock(return_value=reply(m.Message(message="deleted")))
    run("secrets")


def test_rooms(api):
    fields = dict(id=ID, member_id=ID, kind="chat", name="SDK example", handle="h", status="active", role="owner")
    summary = m.RoomSummary(**fields, created_at=NOW, delivery_state="none", can_manage=True)
    view = m.RoomView(**fields, messages=m.RoomMessagePage(data=[], next_=None))
    member = m.RoomMemberView(id=ID, account_type="seller", account_id=ID, name="Acme", role="owner", joined_at=NOW)
    api.get("/rooms/me").mock(return_value=reply(view))
    api.post("/rooms/me").mock(
        return_value=reply(m.RoomPostResponse(room_id=ID, message_id=ID, offset=1, routed="me"), 202)
    )
    api.get(f"/rooms/{ID}/members").mock(return_value=reply(m.RoomMembers(data=[member])))
    api.get(f"/rooms/{ID}/delivery").mock(return_value=reply(m.RoomDelivery(connectors=[], can_edit=True)))
    api.get("/rooms").mock(return_value=reply(m.RoomList(data=[summary])))
    api.patch(f"/rooms/{ID}").mock(return_value=reply(summary))
    run("rooms")


@pytest.mark.parametrize("change", [None, "skip"])
def test_documents(api, change):
    api.get("/services").mock(return_value=reply(service_page(service(status="active"))))
    api.get(f"/services/{ID}").mock(return_value=reply(service_detail()))
    api.get(f"/documents/{ID}").mock(
        return_value=reply(
            m.DocumentDetailResponse(
                id=str(ID),
                entity_id=str(ID),
                context_type="service_listing",
                title="Code example",
                is_active=True,
                is_public=True,
                file_content="print(1)",
            )
        )
    )
    # Only the one route its setting needs: the default runs and changes no skip state.
    if change is None:
        api.post(f"/documents/{ID}/execute").mock(
            return_value=reply(m.DocumentExecuteResponse(document_id=str(ID), status="queued", message="ok"))
        )
    else:
        update = api.patch(f"/documents/{ID}").mock(
            return_value=reply(m.DocumentTestStatusResponse(document_id=str(ID), status="skipped", message="ok"))
        )
    run("documents", CHANGE=change)
    if change:
        assert json.loads(update.calls[0].request.content) == {"status": "skip"}


def test_templates(api):
    template = m.ServiceTemplateSummary(
        id=ID,
        name="TEMPLATE_NAME",
        version="1",
        display_name="T",
        service_type="llm",
        status="active",
        parameter_schema=m.ServiceTemplateSummaryServiceTemplateSummaryParameterSchema(),
    )
    api.get("/templates").mock(return_value=reply(m.ServiceTemplateSummariesPublic(data=[template], count=1)))
    api.post("/services/from-template/render").mock(
        return_value=httpx.Response(200, json={"provider_data": {}, "offering_data": {}, "listing_data": {}})
    )
    create = api.post("/services/from-template").mock(
        return_value=reply(m.ServiceUploadResponse(status="queued", message="", task_id="task-1"), 202)
    )
    task_done(api)
    run("templates")
    assert json.loads(create.calls[0].request.content)["template_id"] == str(ID)


@pytest.mark.parametrize("name", ["enrollments", "enrollments_async"])
def test_enrollments(api, name, monkeypatch, capsys):
    monkeypatch.setenv("UNITYSVC_API_BASE_URL", GATEWAY)
    api.get("/services").mock(return_value=reply(service_page(service("acme/digest", "active"))))
    api.get("/enrollments").mock(return_value=reply(enrollment()))
    api.post(f"/enrollments/{ID}/lease").mock(return_value=reply(lease()))
    released = api.post(f"/enrollments/{ID}/lease/return").mock(return_value=reply(status=204))
    # An absolute URL: the router's base_url does not apply to the gateway.
    profile = api.get(url=f"{GATEWAY}/me/profile").respond(200, json={"profile": {"name": "Jo"}})
    if name == "enrollments":
        notify = api.post(url=f"{GATEWAY}/notify").respond(200, json={})
    run(name)
    assert profile.calls[0].request.headers["authorization"] == "Bearer svcpass_leased"
    assert released.called
    if name == "enrollments":
        assert notify.called
    else:
        assert "Jo" in capsys.readouterr().out


def test_errors(api, capsys):
    api.get("/services/00000000-0000-0000-0000-000000000000").respond(404, json={"detail": "Service not found"})
    run("errors")
    assert "no such service" in capsys.readouterr().out


def test_async_list(api):
    api.get("/services").mock(return_value=reply(service_page(service(status="active"))))
    api.get("/service-groups").mock(return_value=reply(m.CursorPageServiceGroupPublic(data=[group()], has_more=False)))
    api.get("/promotions").mock(return_value=reply(m.CursorPagePriceRulePublic(data=[promotion()], has_more=False)))
    run("async_list")


def test_an_enrollment_that_fails_does_not_stop_the_scan(api, monkeypatch, capsys):
    monkeypatch.setenv("UNITYSVC_API_BASE_URL", GATEWAY)
    rows = enrollment()
    rows.data.append(rows.data[0])
    api.get("/services").mock(return_value=reply(service_page(service("acme/digest", "active"))))
    api.get("/enrollments").mock(return_value=reply(rows))
    api.post(f"/enrollments/{ID}/lease").mock(return_value=reply(lease()))
    api.post(f"/enrollments/{ID}/lease/return").mock(return_value=reply(status=204))
    profile = api.get(url=f"{GATEWAY}/me/profile").mock(
        side_effect=[httpx.Response(403), httpx.Response(200, json={"profile": {}})]
    )
    notify = api.post(url=f"{GATEWAY}/notify").respond(200, json={})
    run("enrollments")
    assert profile.call_count == 2 and notify.call_count == 1
    assert "403" in capsys.readouterr().out


@pytest.mark.parametrize(
    "name, said",
    [
        ("list_services", "no active service"),
        ("submit", "no draft or rejected service"),
        ("documents", "no document"),
        ("enrollments", "no active enrollment"),
        ("enrollments_async", "no active enrollment"),
    ],
)
def test_nothing_matches(api, name, said, capsys):
    api.get("/services").mock(return_value=reply(service_page()))
    run(name)
    assert said in capsys.readouterr().out


def fragments() -> list[str]:
    """The Python written on the guide itself, rather than included from a script."""
    blocks = re.findall(r"^```python\n(.*?)^```", GUIDE.read_text(encoding="utf-8"), re.M | re.S)
    return [block for block in blocks if not block.startswith("--8<--")]


def test_guide_fragments(api, monkeypatch):
    monkeypatch.setenv("UNITYSVC_SELLER_API_KEY", "svcpass_test")
    monkeypatch.setenv("UNITYSVC_SELLER_API_URL", API)
    connect, change = fragments()  # a new fragment needs checking here
    exec(connect, {})

    patch = api.patch(f"/services/{ID}").mock(return_value=reply(m.ServiceUpdateResponse(id=str(ID))))
    delete = api.delete(f"/services/{ID}").mock(
        return_value=reply(m.ServiceDeleteResponse(can_delete=True, message="ok"))
    )
    with Client.from_env() as client:
        exec(change, {"client": client, "service_id": str(ID)})
    # Every key sent is one the API declares: it ignores any other without an error.
    declared = set(m.ServiceUpdate(status=None, visibility=None, routing_vars=None, price=None).to_dict())
    bodies = [json.loads(call.request.content) for call in patch.calls]
    assert [list(body) for body in bodies] == [["visibility"], ["price"], ["status"]]
    assert set().union(*bodies) <= declared
    assert delete.call_count == 2


def test_every_example_is_tested_and_shown():
    names = {path.stem for path in EXAMPLES.glob("*.py")}
    source = Path(__file__).read_text(encoding="utf-8")
    assert names <= set(re.findall(r'"(\w+)"', source))
    shown = set(re.findall(r'--8<-- "docs/sdk-examples/(\w+)\.py"', GUIDE.read_text(encoding="utf-8")))
    assert shown == names
