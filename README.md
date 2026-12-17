# unitysvc-sellers

Python SDK and CLI for the [UnitySVC](https://unitysvc.com/) seller
API (`https://seller.unitysvc.com/v1`). This package provides:

1. **`unitysvc_sellers`** — a typed Python package (sync `Client` +
   async `AsyncClient`) that wraps the upstream REST API into
   importable, type-checked method calls.
2. **`usvc_seller`** — a CLI built on top of the SDK for day-to-day
   seller operations (catalog management, secret rotation, service
   lifecycle) without writing code.

| | Guide | Reference |
|-|-------|-----------|
| **Upstream API** | | [Swagger UI](https://seller.unitysvc.com/docs) · [ReDoc](https://seller.unitysvc.com/redoc) |
| **Python SDK** | [SDK Guide](https://unitysvc-sellers.readthedocs.io/en/latest/sdk-guide/) | [SDK Reference](https://unitysvc-sellers.readthedocs.io/en/latest/sdk/reference/) (auto-generated from docstrings) |
| **CLI** | [Quick Start](https://unitysvc-sellers.readthedocs.io/en/latest/getting-started/) | [CLI Reference](https://unitysvc-sellers.readthedocs.io/en/latest/reference/cli/) (auto-generated from `typer`) |

## What this package manages

The package is organized around the **kinds of data a seller works with**. Each
has a CLI command group and an SDK namespace.

| Domain | Where | What it is | Key actions |
|---|---|---|---|
| **specs** | local | Service data as files — explicit `provider` + `offering` + `listing` folders, or param files that reference local/system templates | validate · format · test · **upload** |
| **services** | remote | Your live and in-review services | list · show · submit · withdraw · deprecate · set-visibility · **update** |
| **groups** | local + remote | Service groups *you* author and upload to bundle related services | **author + upload** · list · show · delete |
| **promotions** | local + remote | Price rules *you* author and upload to discount your services for customers | **author + upload** · list · show · activate · pause · delete |
| **secrets** | remote | Named secret values (upstream API keys), referenced by name | list · show · set · delete |
| **templates** | remote | The platform's catalog of service templates you can instantiate | list · show |

There is one file-based route to creating services: put service definitions
under **`specs/`** and run `specs upload`. A definition can be a full spec folder,
a param file rendered by a local template, or a param file that names a system
template and is rendered by the backend. If that system template is attached to a
PlatformService, the backend adds the resulting private service as a platform
member after review activation. **Groups** and **promotions** you author are
uploaded separately, with `groups upload` and `promotions upload` (the files in
`groups/` and `promotions/`, upserted by name).

### Platform-member lifecycle overrides

A platform member is a system-template parameter file beneath
`member-services/<platform>/<provider>/<member>.json`. To deliberately
retire one without changing a generated base file, add its sibling override:

```json
// member-services/llm-fast/acme/model.override.json
{
  "parameters": {"status": "deprecated"}
}
```

Parameter-file overrides are deep-merged before validation, expansion, and
upload, so this uses exactly the same `parameters.status` rendering path as an
automatically retired member. Remove the override to restore the template
default (`ready`) when the generated base file has no retirement marker.
`deprecate-missing` writes the same status to
the generated base parameter file for members absent from its upstream source;
when that member reappears, it removes only that base marker, leaving an
intentional override authoritative.

→ Full docs: [Services](https://unitysvc-sellers.readthedocs.io/en/latest/services/)
(the spec model + the two routes + status lifecycle) ·
[Service Templates](https://unitysvc-sellers.readthedocs.io/en/latest/service-templates/)
(system templates, platform services, your own populators) ·
[File Schemas](https://unitysvc-sellers.readthedocs.io/en/latest/file-schemas/)
(every field and option).

## Install

```bash
pip install unitysvc-sellers
```

This pulls in [`unitysvc-core`](https://pypi.org/project/unitysvc-core/)
for the shared data models, JSON schemas, and generic file validator;
plus `httpx`, `attrs`, `typer`, and `rich`.

This release requires `unitysvc-core>=0.3.0`, which types
`upstream_access_config` channels and moves enrollment parameters from the
listing to the channel that reads them. Specs written for older releases need
migrating; see
[Migrating to unitysvc-core 0.3.0](https://unitysvc-sellers.readthedocs.io/en/latest/file-schemas/#migrating-to-unitysvc-core-030).

## Programmatic usage

```python
from unitysvc_sellers import Client

client = Client(api_key="svcpass_...")  # or Client.from_env()

# List services — iterate the page directly (the result is a ServiceList).
for svc in client.services.list(limit=50, status="active"):
    print(svc.id, svc.name, svc.status)

# Fetch one — `svc` is a Service active-record bound to its id.
svc = client.services.get(service_id)
print(svc.name, svc.status)

# Mutate via the bound handle (no need to re-pass the id).
svc.update({"visibility": "public"})
svc.submit()  # submit for review: status "pending" and activation tests

# Promotions — upsert returns a Promotion bound to its id.
promo = client.promotions.upsert({
    "name": "summer-2026",
    "scope": {"customers": "*"},
    "pricing": {"type": "multiply", "factor": "0.80"},
    "status": "active",
})
promo.update({"status": "paused"})

# Service groups — same pattern.
grp = client.groups.upsert({"name": "premium", "service_ids": [...]})
grp.update({"display_name": "Premium tier"})

# Push a catalog directory. Services, promotions and groups are separate calls.
result = client.upload("./my-catalog")  # services, left as drafts
print(f"services: {result.services.success}/{result.services.total}")
client.upload_promotions("./my-catalog")  # ./my-catalog/promotions/
client.upload_groups("./my-catalog")  # ./my-catalog/groups/
```

### Configuration

| Source     | Default                                   | Override                                                    |
|------------|-------------------------------------------|-------------------------------------------------------------|
| API key    | (required)                                | `Client(api_key=...)` / `UNITYSVC_SELLER_API_KEY`           |
| Base URL   | `https://seller.unitysvc.com/v1`          | `Client(base_url=...)` / `UNITYSVC_SELLER_API_URL`          |
| Timeout    | 30 s                                      | `Client(timeout=...)`                                       |

The seller context is encoded entirely in the API key (`svcpass_...`),
so no separate `seller_id` argument is required.

**Env var naming:** env vars are namespaced to the seller role
(`UNITYSVC_SELLER_API_KEY`, `UNITYSVC_SELLER_API_URL`) so a single
host can run both the seller SDK and the future customer SDK side by
side without collision — each picks up its own credentials.

**URL layout:** the SDK's generated paths are semantic resource paths
(`/services/{id}`, `/documents/{id}`, `/promotions`, `/service-groups`)
with no `/seller` wrapper. The seller scope is carried by the
subdomain + API key. The same generated SDK works against any
deployment layout without regeneration:

```python
# Default: production seller subdomain
Client()  # reads UNITYSVC_SELLER_API_URL or defaults to
          # https://seller.unitysvc.com/v1

# Staging
Client(base_url="https://seller.staging.unitysvc.com/v1")

# Local development against a running backend
Client(base_url="http://localhost:8000/v1/seller")
```

### Secrets

Manage encrypted seller secrets (API keys, tokens, credentials).
Values are **write-only** — only metadata is ever returned. The API
mirrors GitHub's secrets API: `set(name, value)` is idempotent and
covers both create and rotate.

```python
# List all secrets (metadata only)
secrets = client.secrets.list()
for s in secrets.data:
    print(s.name, s.created_at)

# Get one secret's metadata by name
meta = client.secrets.get("OPENAI_API_KEY")

# Create or rotate (idempotent)
client.secrets.set("OPENAI_API_KEY", "sk-...")

# Delete a secret (immediate effect on running services)
client.secrets.delete("OPENAI_API_KEY")
```

**Methods:**

| Method | Parameters | Returns | Description |
|--------|-----------|---------|-------------|
| `secrets.list(skip=0, limit=100)` | `skip`, `limit` | `SecretsPublic` | List secrets (metadata only) |
| `secrets.get(name)` | `name: str` | `SecretPublic` | Get one secret's metadata |
| `secrets.set(name, value)` | `name: str`, `value: str` | `SecretPublic` | Idempotent create-or-replace |
| `secrets.delete(name)` | `name: str` | `None` | Permanently delete a secret |

Secret names must be uppercase with underscores (e.g. `OPENAI_API_KEY`,
`STRIPE_SECRET`). Names starting with `__` are reserved for platform use.

### Pagination

`services.list`, `promotions.list`, and `groups.list` use
**cursor-based pagination**. Each call returns an iterable list
wrapper (`ServiceList`, `PromotionList`, `GroupList`) that exposes
`data`, `next_cursor`, `has_more`, and `next_page()`:

```python
# Single page — iterate the wrapper directly
page = client.services.list(limit=50)
for svc in page:
    print(svc.name)

# Manual pagination via next_page()
while page.has_more:
    page = page.next_page()
    for svc in page:
        ...

# Or let the SDK walk every page for you
for svc in client.services.iter_all(status="active"):
    print(svc.name)
```

The CLI list commands accept `--cursor` and `--all` (to auto-follow
cursors and render the combined result).

### Async client

The same API surface is exposed as `AsyncClient` for use in asyncio
contexts (FastAPI, Starlette, Trio-via-anyio, scripts using
`asyncio.run`). Sync iteration walks the current page; for full
iteration use `iter_all()`:

```python
import asyncio
from unitysvc_sellers import AsyncClient

async def main():
    async with AsyncClient(api_key="svcpass_...") as client:
        # One page at a time.
        services = await client.services.list(limit=50)
        for svc in services:
            print(svc.id, svc.name)

        # Or every page, automatically:
        async for svc in client.services.iter_all(status="active"):
            print(svc.id, svc.name)

        # Active-record mutations work the same way.
        promo = await client.promotions.get(promo_id)
        await promo.update({"status": "active"})

asyncio.run(main())
```

The async resource methods mirror those on `Client`. `AsyncClient` itself has
no `upload`, `upload_file`, `upload_promotions` or `upload_groups`; use `Client`
for those (`client.services.upload` exists on both). The remote `usvc seller services|promotions|groups`
commands all use `AsyncClient` under the hood.

### Errors

All errors are subclasses of `unitysvc_sellers.SellerSDKError`:

```python
from unitysvc_sellers import (
    SellerSDKError,
    AuthenticationError,   # 401
    PermissionError,       # 403
    NotFoundError,         # 404
    ValidationError,       # 400, 422
    ConflictError,         # 409
    RateLimitError,        # 429
    ServerError,           # 5xx
    APIError,              # base for everything above
)
```

Each carries `status_code`, `detail` (parsed body if JSON), and
`response_body` for debugging.

## CLI: `usvc_seller`

The CLI has two sets of commands:

- `usvc seller specs ...` — **local** operations on a `specs/` repo (no network)
- `usvc seller services|templates|promotions|groups|secrets ...` —
  **remote** operations against the seller backend, all using the SDK's
  `AsyncClient` under the hood

### Local commands (`specs`)

```
usvc seller specs validate [SPECS_DIR]           # schema + catalog-layout validation
usvc seller specs format   [SPECS_DIR]           # normalize JSON/TOML/MD files
usvc seller specs populate [SPECS_DIR]           # run the repo's populator (templates/config.json)
usvc seller specs show     SERVICE_NAME          # expanded data for one service
usvc seller specs list     services|providers|offerings|listings|sellers [SPECS_DIR]
usvc seller specs list-tests [NAME]              # list local code-example / connectivity tests
usvc seller specs run-tests  [NAME]              # run them locally
usvc seller specs show-test  SERVICE             # show last local test result
usvc seller specs upload     [NAME]              # upload services
        [--api-key svcpass_...]                  #   defaults to $UNITYSVC_SELLER_API_KEY
        [--base-url https://...]                 #   defaults to $UNITYSVC_SELLER_API_URL or https://seller.unitysvc.com/v1
```

`NAME` is a `service_name` (= `listing.name`) — a literal or an fnmatch pattern
(`'cohere/*'`); omit it to act on the whole repo.

### Remote commands (require `$UNITYSVC_SELLER_API_KEY` or `--api-key`)

```
# Services — NAME is a service_name (= listing.name), literal or fnmatch pattern
usvc seller services list [NAME] [--status STATUS] [--provider NAME]
                          [--fields id,name,...] [--format table|json]
usvc seller services show           [NAME] [--format table|json]
usvc seller services submit         [NAME] | --all [--provider NAME] [--yes]
usvc seller services withdraw       [NAME] | --all [--provider NAME] [--yes]
usvc seller services deprecate      [NAME] | --all [--provider NAME] [--yes]
usvc seller services set-visibility VISIBILITY [NAME] | --all   # public|unlisted|private
usvc seller services delete         [NAME] | --all [--status STATUS] [--yes]
usvc seller services update [NAME]
        [--visibility public|unlisted|private]
        [--set-routing-var key=value | '{json}']        (repeatable)
        [--remove-routing-var key]                       (repeatable)
        [--load-routing-vars path/to.json]
        [--set-price key=value | '{json}' | NUMBER]      (repeatable)
        [--remove-price-field key]                       (repeatable)

# Document tests (registered under services; NAME selects services, doc ids select docs)
usvc seller services list-tests   [NAME] [--all] [--format table|json]
usvc seller services show-test    [DOCUMENT_ID] [--format table|json]
usvc seller services show-test-results [NAME] [--id ID] [--run RUN_ID] [--format table|json]
usvc seller services run-tests    [NAME] [--document-id DOC_ID] [--force]
usvc seller services skip-test    DOCUMENT_ID
usvc seller services unskip-test  DOCUMENT_ID

# System templates — create private template-sourced services from specs/*.json
usvc seller templates list
usvc seller templates show NAME_OR_ID
usvc seller specs upload [NAME] [--submit]

# Promotions
usvc seller promotions list   [--format table|json]
usvc seller promotions show     NAME_OR_ID [--format table|json]
usvc seller promotions activate NAME_OR_ID
usvc seller promotions pause    NAME_OR_ID
usvc seller promotions delete   NAME_OR_ID [--force]
usvc seller promotions upload                              # every file in promotions/

# Service groups
usvc seller groups list   [--status STATUS] [--format table|json]
usvc seller groups show    NAME_OR_ID [--format table|json]
usvc seller groups delete  NAME_OR_ID [--force]
usvc seller groups upload                                  # every file in groups/

# Secrets
usvc seller secrets list   [--format table|json]
usvc seller secrets show   NAME [--format table|json]
usvc seller secrets set    NAME [--value VALUE]   # create or rotate; without --value, reads piped stdin or prompts
usvc seller secrets delete NAME [--force]
```

`promotions activate` / `pause` are sugar over
`PATCH /promotions/{id}` with a `status` field — the backend
consolidated the legacy `/activate` and `/pause` routes.

The legacy `usvc services dedup` command is **not** ported because the
backing endpoint was removed; use
`services delete --all --status draft` instead.

<!-- command-check: ignore -->
The legacy `usvc seller groups refresh` command is **not** ported
either. Dynamic group membership is now refreshed automatically by a
background worker whenever a group is mutated, so there's no manual
refresh step for sellers to invoke.

## Claude Code skill

This repository ships a [Claude Code](https://claude.com/claude-code)
skill at `skills/writing-unitysvc-services/SKILL.md`. Installed
into `<your-repo>/.claude/skills/` or `~/.claude/skills/`, it teaches
Claude the platform's file-organization rules, naming conventions, and
the validate → format → local-tests → gateway-tests → upload pipeline,
so Claude can author services to spec without you having to thread
every rule into the prompt each time. See [Claude Code
Skill](https://unitysvc-sellers.readthedocs.io/en/latest/claude-code-skill/)
for install + usage.

## Layout

```
src/unitysvc_sellers/
├── client.py            # Client (sync) facade
├── aclient.py           # AsyncClient (async) facade
├── exceptions.py        # SellerSDKError + status-code subclasses
├── _http.py             # internal: unwrap generated Response → typed model or APIError
├── resources/
│   ├── services.py      # client.services.{list,get,upload,set_status,...}
│   ├── promotions.py    # client.promotions.{list,get,upsert,update,delete}
│   ├── groups.py        # client.groups.{list,get,upsert,update,delete}
│   ├── documents.py     # client.documents.{get,execute,update_test}
│   ├── aservices.py     # async mirror of services.py
│   ├── apromotions.py   # async mirror of promotions.py
│   ├── agroups.py       # async mirror of groups.py
│   ├── adocuments.py    # async mirror of documents.py
│   └── upload.py        # high-level upload_directory(client, path)
├── _generated/          # openapi-python-client output (do not edit by hand)
│   ├── client.py        #   AuthenticatedClient (httpx + attrs, sync + async)
│   ├── api/seller_services/       #   services_list, services_get, ...
│   ├── api/seller_promotions/     #   promotions_list, promotions_upsert, ...
│   ├── api/seller_service_groups/ #   groups_list, groups_upsert, ...
│   ├── api/seller_documents/      #   documents_get, documents_execute, ...
│   ├── models/          #   one model per schema component
│   └── ...
├── commands/            # Typer command groups for the remote CLI
│   ├── _helpers.py      #   run_async, async_client, model_list,
│   │                    #     resolve_promotion, resolve_service_id, ...
│   ├── services.py      #   `usvc seller services {list,show,submit,...}`
│   ├── tests.py         #   `usvc seller services {list-tests,show-test,run-tests,skip-test,unskip-test}`
│   ├── templates.py     #   `usvc seller templates {list,show}`
│   ├── promotions.py    #   `usvc seller promotions {list,show,activate,pause,delete}`
│   ├── groups.py        #   `usvc seller groups {list,show,delete}`
│   └── secrets.py       #   `usvc seller secrets {list,show,set,delete}`
├── cli.py               # `usvc_seller` Typer entry point
├── data.py              # `usvc seller specs` command group (local)
├── _cli_upload.py       # `usvc seller specs upload` Typer wrapper
├── validator.py         # seller DataValidator (extends unitysvc_core.validator)
├── format_data.py       # `usvc seller specs format`
├── populate.py          # `usvc seller specs populate`
├── example.py           # `usvc seller specs {list-tests,run-tests,show-test}` (local)
├── list.py              # `usvc seller specs list *`
├── output.py            # shared Rich output helpers
└── utils.py             # seller-only helpers + re-exports from unitysvc_core.utils
```

## Regenerating the API client

The low-level client under `src/unitysvc_sellers/_generated/` is
produced by [openapi-python-client] from a filtered copy of the backend
OpenAPI spec at `openapi.json`. To regenerate after a backend change:

```bash
# Requires a sibling checkout of unitysvc/unitysvc with backend/.venv set up
./scripts/generate_client.sh ../unitysvc
```

This script:

1. Dumps `/v1/openapi.json` from the backend's running app via
   `scripts/dump_spec.py`.
2. Filters to seller-tagged operations and sanitizes schema names that
   contain characters openapi-python-client cannot parse (e.g. strips
   the auto-generated pydantic `title` from anonymous inline object
   schemas to avoid `Pricing` / `Terms` collisions).
3. Runs `openapi-python-client generate` with the config in
   `scripts/openapi-python-client.yml`.

The hand-written facades in `unitysvc_sellers/{client,resources}.py`
should rarely change when the spec is regenerated; only the operation
modules under `_generated/api/seller/` and the models under
`_generated/models/` get refreshed.

[openapi-python-client]: https://github.com/openapi-generators/openapi-python-client

## History

This package was split out of
[`unitysvc-services`](https://github.com/unitysvc/unitysvc-services)
(see [issue #99](https://github.com/unitysvc/unitysvc-services/issues/99)).
Shared types + schemas live in
[`unitysvc-core`](https://github.com/unitysvc/unitysvc-core); seller CLI,
the catalog HTTP SDK, and seller-specific catalog utilities live here.

## Roadmap

- `unitysvc_sellers.builders` — catalog-builder helpers
  (`populate_from_iterator`, `render_template_file`, etc.) for
  `unitysvc-services-*` data repositories.
- Attachment-bytes upload — once the backend defines its replacement
  for the old `/seller/documents/upload-attachment` endpoint, the
  `client.upload(...)` orchestrator will inline binary file content
  again instead of requiring `external_url` references.

## License

MIT
