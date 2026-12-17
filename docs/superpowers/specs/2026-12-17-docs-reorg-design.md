# Seller documentation rewrite — design

Date: 2026-12-17. Status: approved, then revised the same day to follow source
code instead of existing docs (see "Revised after approval"). Base
`origin/main`: unitysvc-sellers f5b7f08 (0.3.30), unitysvc-core 3cb7109
(0.3.28), unitysvc caf4960.

## Revised after approval

Source code and data structures are the truth; no existing page or platform
topic is. What changed:

- T1–T7 are not in the code. They stay as the organization, taken from the
  seller docs as typical ways of using the platform's features. How each one is
  specified comes from the code.
- The connectivity-test exemption is withdrawn. The backend requires a test for
  `me_bound` services at upload and runs it in platform mode.
- Passing `specs validate` does not make a service publishable, so examples are
  checked against the backend's extra rules too.
- Only trusted or partner sellers may write their own test scripts.

## Intent

Sellers cannot find where to define each element of a service spec, or when to
use it. The SDK docs grew from an old spec format and CLI and were patched as
commands were added, so the same things are explained in many places and the
copies disagree. Rewrite the whole seller documentation with a clear
organization.

## Goals

- A seller can answer "which file does this go in, and do I need it?" from one page.
- A new seller can go from install to a validated, uploaded service on one page.
- Every fact has one home. Other pages link to it.
- Examples and commands are checked in CI, so they cannot drift silently.

## Non-goals

- Changing the spec format, CLI behaviour or platform behaviour. Where docs and
  code disagree, the docs follow the code, and suspected code bugs are filed.
- Taking a fact from an existing page or topic without finding it in code.
- Documenting proposed or unshipped features in user pages.

## Would make this a failure

- Old and new pages both live on, giving one more layer of patches.
- Links from unitysvc.com into the SDK docs break at any point.
- A hand-written field table that can fall behind the models.

## Approaches considered

| | Layout | Trade-off |
|---|---|---|
| **A (chosen)** | Platform topics say what things are and which to choose. SDK docs say how to write and run them. | Two places, with a clear rule between them. |
| B | Everything in SDK docs; topics become pointers. | One place to maintain, but sellers leave unitysvc.com early. |
| C | Everything in platform topics; SDK repo keeps CLI and SDK reference. | Docs drift more easily from the code they describe. |

## The boundary

| Question | Home |
|---|---|
| What is a channel, enrollment, secret, wallet…? | Platform topic (`unitysvc/frontend/content/topics`) |
| Which service model fits me? How do I get paid? Review, invoices, payouts | Platform topic |
| Which file and field do I write? Which command do I run? | SDK docs (this repo) |

A platform topic may name a field and link to its reference. It holds no field
table and no multi-step command sequence. An SDK page may give one sentence of
context and link to the topic.

## Organization rules

1. Each page has one job: **choose**, **follow a recipe**, **do a task**, or **look up**.
2. Each fact has one home.
3. Reference pages follow the files a seller writes.
4. Services are classified one way: T1–T7, typical ways of using the platform's
   features. They are not types the code knows: each is described by the features
   it uses (channel type, grants, price), and a seller may combine features
   differently. `service_type` and `capabilities` are fields, not
   classifications. The "categories" and "delivery patterns" lists are removed.
5. Only shipped behaviour. Proposals go to `docs/dev-notes/`.
6. Commands are spelled `usvc seller …`; `usvc_seller` is mentioned once as the
   compatibility name.

## Page tree

```
index.md                     what the package is; the three ways in
quickstart.md                install, key, one complete minimal service, upload, submit
choose/
  service-models.md          cartoon chooser: T1–T7, one line each → topic + recipe
  element-map.md             every spec element → file, which models need it, reference link
recipes/
  external-listing.md        T1
  metered-gateway.md         T2, including BYOK and BYOE
  per-customer-gateway.md    T3
  hosted-app.md              T4
  me-services-app.md         T5
  billed-app.md              T6
  human-services.md          T7
  platform-member.md         join a platform service
tasks/
  repository.md              specs/ layout, file formats, service.json, sharing documents
  many-services.md           system templates, param files, your own templates, populate
  secrets.md                 manifest, mock values, CI secrets and variables
  documents.md               adding documents, presets, template variables
  testing.md                 local and gateway runs, connectivity test, results, skip
  publish.md                 validate, upload, CI (--since, --wait-for-test), submit
  operate.md                 inspect, visibility, revisions, deprecate, delete
  catalog-extras.md          promotions, groups
  rooms.md
  publish-platform-services.md  (restricted sellers)
reference/
  provider.md  offering.md  listing.md
  channels.md  interfaces.md  pricing.md  documents.md
  parameters.md              enrollment params, secret params, variables
  exports.md                 exports and customer access requests
  service-group.md           service_group and promotion files
  names.md                   name grammar, reserved prefixes, CLI selectors
  cli.md (generated)
  claude-code-skill.md
sdk/
  guide.md                   how to do things from Python; REST API links
  reference.md (generated)
```

### Python SDK

A top-level section, as easy to find as the CLI.

- `sdk/guide`: short examples organized by what the reader wants to do, led by
  the wrapper objects (`Service`, `Group`, `Promotion`) returned by
  `client.services`, `client.groups` and `client.promotions`. Also sync and
  async, pagination, exceptions and the managers without wrappers. It does not
  repeat spec fields; it links to `reference/`.

```python
from unitysvc_sellers import Client

client = Client.from_env()
for svc in client.services.list():        # Service objects
    print(svc.id, svc.status)

svc = client.services.get(service_id)
svc.submit()                              # submit for review
```

- `sdk/reference`: generated from the code, covering the wrapper and list
  classes and every `client.*` namespace. Today's page omits the wrappers,
  `templates` and `enrollments`.
- Endpoints: no page of our own. A short "REST API" part of the guide links to
  <https://seller.unitysvc.com/docs> (Swagger) and
  <https://seller.unitysvc.com/redoc>, which the running server generates.
- Guide examples are real `.py` files included by snippet and type-checked in
  CI and run against a mocked server. This does not prove behaviour against the
  real server.

### Service model chooser

`choose/service-models` shows each model with its cartoon, so a seller can
choose without leaving the SDK docs, while nothing is maintained twice.

```
[cartoon: metered gateway]
Write this if customers call your API through the gateway.
→ How it works (platform topic)   → Write the spec (recipe)
```

- Cartoons are displayed from their published addresses,
  `https://unitysvc.com/docs/service-models/<file>.svg`. No copy is kept in
  this repo; they are drawn and changed only in `unitysvc`.
- SDK-side text is one "write this if…" line and a short image description
  (alt text) per cartoon. How a model works, billing and payouts stay in the
  `seller` topic.
- Each cartoon links to its recipe. T2 shows the main cartoon and the BYOK and
  BYOE variants. There is no T0 entry.
- Accepted costs: the images need unitysvc.com to be reachable, and renaming
  one there breaks this page until the address is updated. CI checks the
  addresses, so a rename is caught at the next run here.
- Rejected: copying the text and SVGs here (two sets to keep in step); no
  chooser page, only a link to the `seller` topic (less to maintain, but a
  reader who starts in the SDK docs has to leave to get oriented).

### Element map (the new central page)

First, a short table of what makes each pattern, in platform features:

| | Pattern | Features used |
|---|---|---|
| T1 | ads only | no channel; product links |
| T2 | metered gateway | gateway channel with your key (`unbound`), or the customer's key or endpoint (`secret_bound`) |
| T3 | per-customer gateway | `enrollable` channel with parameters |
| T4 | hosted app | container channel |
| T5 | Me services app | `me_bound` channel without endpoint; no channel if no access is requested |
| T6 | billed app | T5's channel requesting `service:bill`, with prices |
| T7 | human services | T6 plus `resource:room` |

Then one row per element an author can write: element, file, T1…T7 (required,
optional, not allowed, or variant), and the link to the reference section.

The features that define a pattern come from the seller docs. Whether an element
is required or refused comes from the code (unitysvc-core validator or model, or
a backend ingest or submit check), and each cell cites it. "Required" means
needed to publish, not only to pass `specs validate`. An element the pattern
normally uses but the code does not demand is marked "typical". The data is one
YAML file read by both the page and the CI check.

### Recipe shape

Each recipe has: who it is for (two lines and a topic link), the files, a
complete example that passes `specs validate` and the publish rules below, what
to change, how to test it, and links to reference. No field explanations on the page itself.

Each spec file is shown in two tabs:

- **TOML (first, so shown by default):** annotated. Each element is marked
  required or optional for this model, and a numbered marker opens one line and
  a link to the reference section that defines it.
- **JSON:** the same content without comments, since most existing seller repos
  use JSON.

```toml
name = "openai/gpt-4@premium"        # required (1)
display_name = "GPT-4 Premium"       # optional
```

- The TOML file is the only one written by hand. It is a real file under
  `docs/examples/<model>/specs/…`; the JSON copy is generated from it into a
  separate directory (one service cannot be defined by both files at once).
- Both tabs are included by snippet, so the page and the validated files are the
  same text. CI validates both, and fails if the JSON copy is stale or a
  required/optional label disagrees with the element map.
- Publish rules that `specs validate` does not check, so CI checks them on the
  examples: `status: ready` in all three files; a gateway channel has
  `user_access_interfaces`; every `me_bound` channel is covered by a
  connectivity test; a container channel is not mixed with others; a
  channel-keyed `list_price` names real channels.
- Test scripts and code examples use `$doc_preset`, which any seller may
  upload. No preset tests a `me_bound` service, so T5–T7 use a custom script
  and their pages say that today only trusted or partner sellers can publish
  them.
- The `platform-member` recipe is JSON only: `.toml` param files are silently ignored.
- Tabs (`pymdownx.tabbed`) and code annotation are already enabled; add
  `content.tabs.link` so a reader's choice carries across the page. Annotated
  snippets have not been tried here.

### Reference pages

A script reads the `unitysvc-core` models and writes field tables (name, type,
required, default, description) between markers in each reference page. Prose
outside the markers is hand-written: rules the model cannot express, and one
short example. CI fails when a table is stale, as it does for the CLI reference.
Many fields have no description today; adding them is a `unitysvc-core` change
and release that comes before the reference phase.

## Where current content goes

Paths are under `docs/`. "Drop" means the content is obsolete or duplicated.

| Current | Goes to |
|---|---|
| `index.md` | `index.md`, shortened |
| `getting-started.md` | `quickstart.md` |
| `services.md` | parts → `tasks/repository`, `tasks/publish`; status list → platform `service` topic |
| `service-types.md` | categories, delivery patterns, comparison: drop. Managed/BYOK/BYOE → `recipes/metered-gateway`. Multi-channel, multi-server, capacity → `reference/channels`. Recurrent, subscription → `reference/listing`. Groups → `tasks/catalog-extras`. Capability pools → platform topic |
| `service-templates.md`, `guides/create-from-template.md`, `guides/param-files.md`, `guides/generate-catalog.md` | `tasks/many-services` |
| `guides/platform-service-members.md` | `recipes/platform-member` |
| `guides/publish-platform-services.md` | `tasks/publish-platform-services` |
| `guides/choose-a-service-model.md` | §1–4 → platform `seller` topic (merge what is missing); §5 specs → recipes; §5.8 T0 → a variant in `recipes/me-services-app`; §6–7 → `dev-notes/` |
| `guides/author-specs.md` | `tasks/repository`, `tasks/publish` |
| `guides/operate-services.md` | `tasks/operate` |
| `guides/container-services.md` | `recipes/hosted-app`; instance spec and storage → `reference/channels` |
| `guides/catalog-extras.md` | `tasks/catalog-extras` |
| `guides/rooms.md` | `tasks/rooms` |
| `seller-lifecycle.md` | upload, `--since`, `--wait-for-test`, enable-testing → `tasks/publish`; visibility, revisions → `tasks/operate`; developer accounts, invoices, payouts → platform `seller` and `invoices-payouts` topics |
| `documenting-services.md` | `tasks/documents`; field and category tables → `reference/documents` |
| `code-examples.md` | `tasks/testing`; presets and Jinja variables → `tasks/documents` |
| `file-schemas.md` | split across `reference/*`; BYOK → `recipes/metered-gateway`; secrets ownership → `tasks/secrets`; migration notes → `dev-notes/` |
| `pricing.md` | `reference/pricing`; `description` writing guide stays on that page as one section; backend cost formulas → `dev-notes/` |
| `naming-conventions.md` | `reference/names`; interface addresses → `reference/interfaces` |
| `secrets-and-variables.md` | `tasks/secrets` |
| `exports-and-dependencies.md` | `reference/exports`; gateway internals → `dev-notes/` |
| `tech-notes/user-access-interface-template.md` | `reference/interfaces`; the retired `raw` block: drop |
| `cli-reference.md`, `claude-code-skill.md` | `reference/` |
| `sdk-guide.md` | `sdk/guide`, reorganized by task |
| `sdk-reference.md` | `sdk/reference`; its Rooms examples → `sdk/guide` |
| `README.md` | install, one example, links. CLI cheat sheet, layout block: drop |
| `skills/writing-unitysvc-services` | keep the agent's runbook (pipeline, rules, failure modes); replace copied reference with links |

## Keeping links working

About 20 distinct pages and anchors are linked from unitysvc.com topics and
other repositories, and Read the Docs `latest` follows `main`. So:

- A page that moves gets an `mkdocs-redirects` entry in the same PR.
- Redirects cannot map anchors. A page with linked anchors (`file-schemas.md`,
  and `guides/container-services.md` for `#persistent-storage`) stays as a stub
  carrying those anchors, each one line pointing to the new page, until the
  platform topics are updated and deployed.
- CI checks every link and anchor, including a committed list of inbound ones.

## Checks added to CI

| Check | Catches |
|---|---|
| `specs validate` and `specs format --check` on `docs/examples/` | examples that no longer load |
| Every `usvc seller …` line in docs and skill parsed against the Typer tree (commands and options) | commands that do not exist |
| Generated reference tables up to date | fields added or removed |
| Recipe examples and their required/optional labels agree with the element map | map and recipes drifting |
| Generated JSON examples match their TOML source | the two tabs drifting |
| Type check of the SDK guide examples, and a run against a mocked server | methods that do not exist, including on wrapper objects, which a type check misses |
| `mkdocs build --strict`, with its output no longer filtered away | broken links and anchors |
| Each cartoon address in `choose/service-models` returns an image | renamed or removed cartoons |

The current docs job pipes `mkdocs build --strict` through `grep … || true`,
which hides failures.

## Delivery

One PR per phase; the site is coherent after each.

1. **Checks and quick fixes.** Command check, fixed link check, and correction of
   the commands that do not exist (`specs upload --type`/`--name`, `services
   activate`, `params …`, `secrets create`, `secrets set --value-file`), including
   the platform `service-template` topic.
2. **Skeleton.** New navigation, redirects, element map, cartoon chooser (with
   topic links; recipe links are added in phase 5).
2a. **Platform topics, additions** (`unitysvc` PR, deployed before phase 5):
   receive the decision content and the developer-account, invoice and payout
   text that the SDK pages will lose.
3. **Core descriptions** (`unitysvc-core` PR and release).
4. **Reference.** Generator and reference pages, including `sdk/reference`;
   `file-schemas.md` becomes a stub.
5. **Recipes** and their examples.
6. **Task pages** and `sdk/guide`; delete the pages they replace.
7. **Links and skill** (`unitysvc` PR to repoint links; skill here); remove stubs
   after it deploys.

A new page and the removal of the text it replaces land in the same PR. Across
the two repositories, the platform addition deploys first.

## Known errors to fix while rewriting

Found by reading docs against the code; re-verify each when the page is written.

- `currency` is documented on offering/listing and inside a price; a price
  rejects it.
- External services: one page declares an `external` channel, the reference says
  there is none.
- Old layout (`data/…/services/`, `provider.toml`, `seller.json`), `schema`
  fields and retired keys (`storage_type`, `ops_testing_parameters`) are still
  shown.
- Examples use invalid `service_type` values (`speech_to_text`,
  `audio_transcription`); the `pricing.md` service file example is invalid.
- `local_testing` is spelled `localtesting` in the skill pages.
- `code_examples` for `code_example`.
- Platform member pricing is described as both template-fixed and seller-set.
- SDK pages name `client.secrets` methods `create` and `rotate`; only `list`,
  `get`, `set` and `delete` exist.
- Pages present T1–T7 as types the spec declares; they are patterns.
- Undocumented: `request_rules`, character pricing, access request `default`,
  export option `readOnly`.

## Left to the builder

Page wording, order within a page, the generator's implementation, and the exact
format of the element map data file.

## Code issues found (file them; not part of this work)

- `specs validate` passes specs that upload or submit refuses (the publish
  rules above).
- A standard seller cannot publish a `me_bound` service: custom scripts need a
  trusted or partner seller, and no preset tests it.
- `run-tests` output says upload skips failed services and names an
  `--ignore-test-status` option; neither exists.
- A misspelled local template name is treated as a system template and passes
  `specs validate`.
- `specs format` does not check TOML syntax, although its docstring says so.
- The generated docstring in
  `src/unitysvc_sellers/_generated/api/seller_services/services_upload.py` tells
  users to run `specs upload --auto-submit`; the option is `--submit` (backend
  fix).
- The docs command check (`scripts/docs_tools/commands.py`) does not count
  arguments, misses a command wrapped onto a second line, and reports combined
  short options such as `-lf`.
