# Python SDK guide

`unitysvc-sellers` includes the Python client that the `usvc seller` commands
use. This repository's tests run the Python on this page, whole scripts and
short fragments, against a mocked API, not a live platform. Read a script before
you run it, since it may change your account, and replace names such as `acme/chat-api` with your own. Every class
and method: [SDK reference](reference.md).

## Install and connect

```bash
pip install unitysvc-sellers
```

Python 3.11 or later.

| Variable | Purpose |
|---|---|
| `UNITYSVC_SELLER_API_KEY` | your seller API key (`svcpass_…`), from the UnitySVC dashboard |
| `UNITYSVC_SELLER_API_URL` | the seller API, by default `https://seller.unitysvc.com/v1` |

```python
from unitysvc_sellers import Client

with Client.from_env() as client:  # reads both variables
    ...

with Client(api_key="svcpass_...") as client:  # or pass the key
    ...
```

`Client()` with no `api_key` raises `TypeError`; use `Client.from_env()`, which
raises `RuntimeError` when the key variable is unset. The key identifies the
seller, so no method takes a seller id.

## Clients and results

Use `Client` in scripts and jobs, and `AsyncClient` in `asyncio` code. Both have
the namespaces `services`, `templates`, `documents`, `groups`, `promotions`,
`enrollments`, `rooms`, `secrets` and `tasks`, and the async methods are
awaited. `AsyncClient` has no `upload`, `upload_file`, `upload_promotions` or
`upload_groups`; `AsyncClient.services.upload` and `.upload_pooled_service`
exist.

Three namespaces return objects with methods:

| Namespace | Object (async) | List (async) |
|---|---|---|
| `services` | `Service` (`AsyncService`) | `ServiceList` (`AsyncServiceList`) |
| `groups` | `Group` (`AsyncGroup`) | `GroupList` (`AsyncGroupList`) |
| `promotions` | `Promotion` (`AsyncPromotion`) | `PromotionList` (`AsyncPromotionList`) |

An object has the fields of its record and methods bound to its id, such as
`group.update(...)`. A list holds one page: iterate it, call `next_page()`, or
use `iter_all()` to walk every page. The other namespaces return plain models.

```python
--8<-- "docs/sdk-examples/async_list.py"
```

## Find your services

```python
--8<-- "docs/sdk-examples/list_services.py"
```

`list` also filters by `status`, `visibility`, `service_type`, `channel_type`,
`name`, `provider` and `ids`. `name` matches more than the exact service name,
so compare `svc.name` when you want one service.

!!! warning "A service from `get()` is for reading"
    Its fields are `service_id` and `service_name`, not `id` and `name`. Its
    methods (`refresh`, `update`, `delete`, `submit`, `mark_pending`,
    `run_tests`) raise `AttributeError`, and so do `print(svc)` and `repr(svc)`.
    Those work on the services of `list` and `iter_all`. With only an id, call
    the namespace: `client.services.update(service_id, body)`.

## Test and submit

```python
--8<-- "docs/sdk-examples/submit.py"
```

- `submit()` checks the content, sets the service `pending` and starts the
  platform's tests, which decide `active`, `review` or `rejected`
  ([submit](../tasks/publish.md#submit)). It returns before they finish.
- `mark_pending()` only sets the status, so that you can call a draft through
  the gateway yourself; set it back to `draft` before `submit()`.
- `run_tests()` runs the service's documents on the platform, also on a draft,
  and waits (by default up to `timeout=600` seconds). It also takes `document_id`, `category`
  and `force`, which runs again what already passed. On a row that fails,
  `outcome` can say `platform_fault` (the upstream answered directly, the gateway
  did not) or `upstream_fault` (both failed).
  `client.services.test_results(service_id)` lists the recorded runs, and
  `test_run_output(service_id, run_id)` gives one run's output.

## Change or remove a service

```python
client.services.update(service_id, {"visibility": "public"})
client.services.update(service_id, {"price": {"type": "constant", "price": "1.00"}})
client.services.update(service_id, {"status": "deprecated"})  # retire a live service
client.services.delete(service_id, dryrun=True)  # would it be deleted?
client.services.delete(service_id)  # permanent: a service that was never active
```

- `update` takes `status`, `visibility`, `routing_vars` and `price`. It ignores
  any other key without an error, `list_price` included.
- `price` and `routing_vars` change only on an `active` service, and not on one
  made from a template. The next revision that becomes active brings back what
  its spec says.
- Which status changes are allowed, and when a service can be deleted:
  [operate](../tasks/operate.md).

## Upload a catalog

`client.upload(data_dir)` sends the services of a
[repository](../tasks/repository.md), waits for the platform to store each one
and writes its `service.json`, as `usvc seller specs upload` does. Groups and
promotions are uploaded separately.

```python
--8<-- "docs/sdk-examples/upload_catalog.py"
```

In GitHub Actions:

```yaml
- name: Upload catalog
  env:
    UNITYSVC_SELLER_API_KEY: ${{ secrets.UNITYSVC_SELLER_API_KEY }}
  run: python scripts/upload_catalog.py
```

The keyword arguments of `client.upload`:

| Argument | Default | Meaning |
|---|---|---|
| `on_progress` | `None` | callable `(kind, status, name, detail)` |
| `name` | `None` | upload only the service with this name |
| `auto_submit` | `False` | also submit each draft for review |
| `state` | `None` | state file; a service unchanged since its last completed ingest is skipped |
| `force` | `False` | with `state`, send everything anyway |
| `verify_remote` | `True` | with `state`, send again any remembered service the platform no longer has |
| `wait_for_test` | `None` | seconds to wait for test verdicts, in `result.tests`; needs `auto_submit` |
| `baseline` | `None` | fingerprints of another copy of the catalog; unchanged services are skipped; not with `state` |
| `baseline_label` | `"the baseline"` | what `baseline` is, for skip messages |
| `no_source` | `False` | send folders without their files, not as [spec ZIPs](../tasks/publish.md#send-without-files-no-source) |
| `bundle` | `None` | send only this `.spec.zip` |
| `sidecar` | `None` | with `bundle`, the identity file to use in place of the one beside the ZIP |

`client.services.upload_specs(zip_bytes, service_status=...)` sends one ZIP and
returns its task; `client.services.download(service_id)` returns a service's ZIP
as bytes. `AsyncClient.services` has both.

`kind` is `"service"`, `"test"`, `"promotion"` or `"group"`; `status` is
`"queued"`, `"ok"`, `"error"` or `"skipped"`. `upload_groups` and
`upload_promotions` take only `on_progress`. The result of `upload` has
`services` (`total`, `success`, `failed`, `skipped`, `errors`), `tests` and
`notes`; the other two return the counts directly. `upload` waits up to 600
seconds for the platform; `unitysvc_sellers.upload.upload_directory` takes the
same choices (with `state_path` for `state`) and also `task_wait_timeout` and
`task_poll_interval`.

### Tasks

Uploads are queued: the call returns a `task_id`.
`client.tasks.get(*task_ids)` reads up to 100 statuses at once, and
`client.tasks.wait(*task_ids, timeout=600, poll_interval=2)` polls until each is
`completed` or `failed`. Both return a dict keyed by task id; an entry has
`status`, `result`, and `error` or `message` on failure. After a timeout, `wait`
returns the last status seen, so check it.

## Create a service from a template

`create_from_template` is the SDK form of the dashboard's *Create from
template*: it makes a draft service from a platform template and your
parameters ([many services](../tasks/many-services.md)).

```python
--8<-- "docs/sdk-examples/templates.py"
```

- A secret parameter takes the **name** of one of your [secrets](#secrets),
  never its value.
- `service_id=` revises a service made earlier from the template.
- `idempotency_key=` (letters, digits, `-`, `_`; at most 128) makes a retry
  safe: for 24 hours, the same key returns the same task id and queues nothing
  more.
- To join a pooled service this way:
  [join a pooled service](../recipes/platform-member.md).

## Documents

The connectivity tests, code examples and other documents of your services.

```python
--8<-- "docs/sdk-examples/documents.py"
```

Set `CHANGE` to skip or unskip the document. Only a code example can be skipped; the platform refuses to skip a connectivity
test ([skip a test](../tasks/testing.md#skip-a-test)). `update_test` takes
`skip` or `pending`: results are recorded only by the platform's own runs.
`execute` runs one document; `services.run_tests` runs them all.

## Secrets

```python
--8<-- "docs/sdk-examples/secrets.py"
```

`secrets` has `list`, `get`, `set` and `delete`; `set` both creates and
replaces. The API never returns the value of a secret: if you lose it, set a new
one. Names and how specs use them: [secrets](../tasks/secrets.md).

## Service groups

```python
--8<-- "docs/sdk-examples/groups.py"
```

## Promotions

```python
--8<-- "docs/sdk-examples/promotions.py"
```

Fields of groups and promotions, and who may create them:
[groups and promotions](../reference/service-group.md).

## Rooms

A room is addressed by its UUID or handle
([Rooms](../tasks/rooms.md) explains kinds and rooms for your customers).

```python
--8<-- "docs/sdk-examples/rooms.py"
```

`update` changes the owner's settings: `name`, a Markdown `description`,
`retention_seconds` or `status` (`active`, or `readonly`, where only the owner
and moderators post). `add_connector(room_id, name, notify=...)` adds a delivery
connector when `delivery.can_edit` is true.

A room reports its retention in four fields:

| Field | Meaning |
|---|---|
| `retention_seconds` | how long it keeps messages |
| `keep_forever` | true when that is indefinitely (`retention_seconds` is null) |
| `max_retention_seconds` | the longest it may keep them: the cap its enrollment's request set, or the kind's maximum; null when neither caps it |
| `owner_sets_retention` | whether the owner may change `retention_seconds`, to 0 or more and at most `max_retention_seconds` |

A `support` or `helpdesk` room keeps every message, and its retention cannot be
changed.

## Enrollments

Find the customers enrolled in your services and act for them, with no webhook:
list the enrollments, lease a key for each, and use it with the customer SDK
([`unitysvc`](https://pypi.org/project/unitysvc/), installed with this package).
The customer client reads `UNITYSVC_API_BASE_URL` for the gateway address.
What a customer lets you use is what your service asks for
([app using Me services](../recipes/me-services-app.md)).

```python
--8<-- "docs/sdk-examples/enrollments.py"
```

With `AsyncClient`, `iter_all` is an async iterator and `lease_key` an async
context manager. Each job leases its own key and opens its own customer client;
do not change the key of a shared client.

```python
--8<-- "docs/sdk-examples/enrollments_async.py"
```

- An enrollment has its id, service, channel, code, status, masked `parameters`
  and timestamps, never the customer's identity.
- A leased key acts for that customer with what they approved. It expires within
  an hour, never after the enrollment, and its plaintext is shown once.
- `acquire_key` and `release_key` are the two halves of `lease_key`, for work
  that outlives one block. Releasing a key twice, or after it was leased again,
  does nothing.
- `lease_key` raises `NotFoundError` for an enrollment outside your services,
  `ValidationError` when it is not active or the customer delegated nothing, and
  `ConflictError` when it has the most live keys it may have.
- A scan tells what is active now, not what changed: compare your running work
  with each complete scan, and do not repeat work or notifications for an
  enrollment you have handled.

## Errors

```python
--8<-- "docs/sdk-examples/errors.py"
```

| Exception | Raised for |
|---|---|
| `AuthenticationError` | 401: key missing, invalid or expired |
| `PermissionError` | 403: the key may not do this |
| `NotFoundError` | 404 |
| `ValidationError` | 400 or 422 |
| `ConflictError` | 409 |
| `RateLimitError` | 429: retry later |
| `ServerError` | 5xx |
| `APIError` | the parent of those above, and any other error status |
| `ResponseParseError` | a success reply this version of the SDK cannot decode |
| `SellerSDKError` | the root of all of these |

An `APIError` has `status_code`, `detail` (the parsed error body, or its text)
and `response_body` (the raw bytes). A request that gets no reply raises an
`httpx` error, not an SDK error. `unitysvc_sellers.PermissionError` has the name
of a Python built-in: import it under another name if you use both.

## REST API

The SDK calls the seller REST API. Its own documentation:
[Swagger UI](https://seller.unitysvc.com/docs) and
[ReDoc](https://seller.unitysvc.com/redoc).
