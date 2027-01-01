---
name: writing-unitysvc-services
description: Author UnitySVC service specs (provider + offering + listing files, a connectivity test, optional code examples) in the `specs/` layout, set up `templates/` + param files when a repo hosts many similar services, and drive each service through the validate → format → run-tests (local upstream) → upload → run-tests (gateway) pipeline. Use this skill whenever the user wants to add, modify, regenerate, or troubleshoot a service in a seller repository (often named `unitysvc-services-*`), or asks for help writing an `offering` / `listing` / `provider` file or a `templates/<name>/*.j2` + param file, even if they don't name the skill. Also use when they mention connectivity tests, BYOK / BYOE / per-enrollment (`plus`) channels, gateway base_urls, customer secrets, or `usvc seller specs` / `services` / `secrets` / `templates` commands. The skill is **rigid** about the verification order (a service is not "ready" until `specs validate`, `specs format`, `specs run-tests` AND `services run-tests` all pass) and about connectivity tests (every service with a channel needs one).
---

# Writing UnitySVC services

A service is a folder of three spec files — a **provider**, an **offering** (what is delivered: the upstream channels, payout, capabilities) and a **listing** (what customers see: the service name, gateway address, list price, documents) — plus test scripts that prove the upstream and the gateway work. This skill is the runbook: what to run, in which order, and what the errors mean. The field-by-field reference lives in the seller docs at <https://unitysvc-sellers.readthedocs.io/en/latest/>; read the page linked from each step instead of guessing. When this skill and the docs disagree, the docs win.

## 0. Before you start

```bash
pip install unitysvc-sellers
usvc seller --version
export UNITYSVC_SELLER_API_KEY="svcpass_..."
```

- The key says which seller you are. Only commands that reach the platform need it (`specs upload`, `services ...`, `secrets ...`, `templates ...`, and `specs expand` of a system-template param file); `specs validate`, `specs format` and `specs run-tests` work without it.
- The commands talk to `https://seller.unitysvc.com/v1`. Set `UNITYSVC_SELLER_API_URL` only when the user names another platform address.
- Run every command from the repository root (the folder holding `specs/`).
- A `401` from any `services` / `upload` command means the key is missing or wrong in the shell that ran it.

Setup in detail: [quick start](https://unitysvc-sellers.readthedocs.io/en/latest/quickstart/).

## 1. Pick the shape before writing anything

Ask how the customer uses the service, pick the matching model, and **copy that recipe's example folder**; each one passes `specs validate` as shipped. Copying a working example is safer than writing from memory: the schemas refuse missing fields and unknown keys.

| The customer… | Recipe |
|---|---|
| finds you in the catalog, then uses and pays at your own site | [T1 external listing](https://unitysvc-sellers.readthedocs.io/en/latest/recipes/external-listing/) |
| calls an API through the gateway, which uses your upstream key | [T2 metered gateway](https://unitysvc-sellers.readthedocs.io/en/latest/recipes/metered-gateway/) |
| … with their own provider key (BYOK) | [T2 with the customer's key](https://unitysvc-sellers.readthedocs.io/en/latest/recipes/metered-gateway/#customer-key) |
| … with their own endpoint (BYOE) | [T2 with the customer's endpoint](https://unitysvc-sellers.readthedocs.io/en/latest/recipes/metered-gateway/#customer-endpoint) |
| enrolls with their own settings that decide where calls go | [T3 per-customer gateway](https://unitysvc-sellers.readthedocs.io/en/latest/recipes/per-customer-gateway/) |
| gets a private copy of your containers run by the platform | [T4 hosted app](https://unitysvc-sellers.readthedocs.io/en/latest/recipes/hosted-app/) |
| uses your off-platform app, which may use their Me services | [T5 app using Me services](https://unitysvc-sellers.readthedocs.io/en/latest/recipes/me-services-app/) |
| uses your off-platform app, billed per unit through the platform | [T6 billed app](https://unitysvc-sellers.readthedocs.io/en/latest/recipes/billed-app/) |
| works with you in a private room | [T7 human services](https://unitysvc-sellers.readthedocs.io/en/latest/recipes/human-services/) |
| (you add capacity to an existing pooled service) | [join a pooled service](https://unitysvc-sellers.readthedocs.io/en/latest/recipes/platform-member/) |

The chooser is [service models](https://unitysvc-sellers.readthedocs.io/en/latest/choose/service-models/); the [element map](https://unitysvc-sellers.readthedocs.io/en/latest/choose/element-map/) says which elements each model needs. T5–T7 need test scripts that only trusted or partner sellers may publish (§6): tell the user before starting one.

## 2. Layout and the rules the tools enforce

```text
specs/<provider>/<service>/       # the folder path IS the service name
├── provider.toml|json
├── offering.toml|json
├── listing.toml|json
└── service.json                  # written by upload; commit it
```

- **`listing.name` equals the folder path under `specs/`** (`specs/acme/chat-api/` → `"acme/chat-api"`). `specs validate` reports "listing name … does not match the folder path".
- **A namespaced name's first segment is `provider.name`.** `offering.name` is the upstream's own name for the thing (a model id), never the service name.
- **One service per folder:** one provider, one offering, one listing file. Each file is JSON or TOML, not both; no `schema` field.
- **`status = "ready"` in all three files.** A missing status is `draft`, and upload refuses a service with any `draft` file ("Cannot publish: … status is 'draft'").
- **`service.json`** holds the platform's id for the service; commit it. When you copy a folder to start another service, **delete the copied `service.json`**, or the upload renames the original service. [How upload uses it](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/publish/#servicejson).
- **Name grammar, reserved gateway prefixes, `@variant` tags:** [names](https://unitysvc-sellers.readthedocs.io/en/latest/reference/names/).

Details: [set up a repository](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/repository/).

## 3. Write the files — where each part is specified

| Part | Rules to read first |
|---|---|
| `user_access_interfaces` (listing) | For an HTTP service write `base_url = "${API_GATEWAY_BASE_URL}/{{ service_name }}"`. `{{ service_name }}` is the only template allowed; never `{{ params.* }}`, `{{ enrollment.* }}`, an external URL or a secret. Enrollments are reached at `/e/<CODE>`, which the platform provides. [Interfaces](https://unitysvc-sellers.readthedocs.io/en/latest/reference/interfaces/#canonical-user-access-interfaces), [gateway paths](https://unitysvc-sellers.readthedocs.io/en/latest/reference/names/#gateway-paths) |
| `upstream_access_config` channels (offering) | Typed by `access_method`; unknown and retired keys are refused. [Channels](https://unitysvc-sellers.readthedocs.io/en/latest/reference/channels/), [credentials and `api_key` values](https://unitysvc-sellers.readthedocs.io/en/latest/reference/channels/#credentials) |
| Enrollment parameters | Declared in the `params` of the channel that reads them, never on the listing. [Parameters](https://unitysvc-sellers.readthedocs.io/en/latest/reference/parameters/) |
| `list_price` / `payout_price` | Amounts are strings (`"0.50"`), never floats. [Pricing](https://unitysvc-sellers.readthedocs.io/en/latest/reference/pricing/) |
| `capabilities` (offering) | A bare entry must be an official id; anything else is `name \| explanation`. [Capabilities](https://unitysvc-sellers.readthedocs.io/en/latest/reference/offering/#capabilities) |
| `documents` | [Add documents](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/documents/) |
| Secrets | [Manage secrets](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/secrets/) |
| Specs written for unitysvc-core before 0.3.0 | [Migrating to 0.3.0](https://unitysvc-sellers.readthedocs.io/en/latest/reference/migrating-core-030/) |

Credentials and settings:

- **A credential is never a plain value or a plain parameter.** It is `${ secrets.NAME }` (yours), `${ customer_secrets.NAME }` (the customer's), or a parameter marked `"type": "string", "writeOnly": true` ([secret parameters](https://unitysvc-sellers.readthedocs.io/en/latest/reference/parameters/#secret-parameters)). A host, port, flag or plain destination URL is an ordinary parameter or a literal.
- **Give secret names a service prefix** (`ACME_API_KEY`, not `API_KEY`): all of a seller's services share one set of names, and so do a customer's.
- **Every required parameter has a value in the channel's `params.testing_defaults`**, which is what the platform tests the channel with. For a secret parameter, write the test value as `${ customer_secrets.NAME }`, the form a customer's enrollment holds; in the platform's tests it reads your own secret `NAME`. Never `${ secrets.NAME }` there: validation and upload accept it, but the gateway refuses it and `services run-tests` fails.
- **A parameter value a customer can end up with never names your secret.** A customer's enrollment parameters may not refer to `${ secrets.X }` (the platform refuses them), so never put a seller-secret reference in a parameter's schema `default`.
- **Never let a customer secret override the `base_url` (or host) of a channel that sends your own key** (`${ secrets.X }`): any customer could point it at their own server and receive your key. Nothing in validation or upload stops this. [Credentials](https://unitysvc-sellers.readthedocs.io/en/latest/reference/channels/#credentials).
- **Do not convert an existing `<X>_secret` parameter in place** (the older `${ customer_secrets.{{ params.X_secret }} }` form). Its enrollments hold a secret *name*; a channel changed to read the parameter as the credential would send that name upstream. Add a secret parameter under a new name instead.

Ask the user, don't invent: the price shape and amounts, whether the customer or the seller supplies the upstream key, and the `routing_key` (for example the `model`) when several services share a path. These are commercial or routing decisions.

## 4. The verification pipeline — not "ready" until all four pass

Run in this order. Each catches a different class of mistake, and later steps assume the earlier ones passed.

```bash
# 1. Schemas and cross-file rules; offline.
usvc seller specs validate

# 2. Canonical formatting, written in place; commit the result.
usvc seller specs format specs

# 3. Run the test scripts against the upstream directly, from this machine.
usvc seller specs run-tests <name> --force

# 4. Upload, so the gateway has a route to test.
usvc seller specs upload <name>

# 5. Run the same scripts on the platform, through the gateway.
usvc seller services run-tests <name> --force
```

A service is ready only when steps 1, 2, 3 and 5 all passed in this session, with no test skipped. "Validate passed" or "it looks right" is not ready.

- **`specs upload` sends each folder as a spec ZIP, and the platform keeps the files.** `--no-source` sends them without files (dashboard Edit stays disabled). It is not a lock: Upload ZIP in the dashboard, or a later upload without the flag, replaces the service, and files already stored stay while content is unchanged. It does not apply to param files. Use it only when the user asks.
- **`specs upload` does not run `specs validate` and does not read local test results.** A service whose local tests failed is uploaded anyway; the order above is what protects the user.
- **`specs run-tests` skips a test whose environment variables are missing**, says which; a skip does not fail the run. A skip is not a pass: export the variables ([values for testing](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/secrets/#values-for-testing)) and run again. It skips tests that passed before; `--force` reruns them. It exits 1 when a test fails.
- **`services run-tests` works on a draft**: the platform makes it routable for the run and restores its status. No `submit` or `set-visibility` is needed to test. It skips `active` services: a name matching only an active service tests nothing unless you pass `--include-active` (or pin one with `--id`). After re-uploading an active service, the name matches the live service and its revision, and the revision is tested.
- **Several rows for one name** (a live service plus its revision): commands that act on one service (`services show`, `services update`) need `--id` with an id prefix of 8 or more characters from `usvc seller services list <name>`.
- `<name>` is the service name (`listing.name`) or a pattern: `acme/*` or the shell-safe `acme/%`. Omitted, `specs` commands act on every service under the current folder. [Selecting by name](https://unitysvc-sellers.readthedocs.io/en/latest/reference/names/#cli-selection).

Testing in detail: [test a service](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/testing/). Upload, `service.json` and revisions: [publish](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/publish/).

**Publishing is a separate step, and only when the user asks for it.** After all four checks pass:

```bash
usvc seller services submit <name> --yes
usvc seller services show <name>
usvc seller services set-visibility public <name> --yes
```

Both ask for confirmation, and without a terminal the prompt fails: pass `--yes`, after the user has agreed. `submit` runs the platform's tests and leaves the service `active`, `review` or `rejected`; an approved service gets the visibility its listing asks for, `unlisted` when it asks none. `usvc seller specs upload <name> --submit` uploads and submits in one step. Statuses, visibility and revisions: [operate live services](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/operate/).

## 5. Many similar services: templates and param files

When a repo hosts many services of one shape (every model of a provider, every notification channel), write the shape once as a template and give each service a param file `specs/<provider>/<name>.json`:

```json
{ "template": "<template>", "parameters": { "model": "..." } }
```

- The param file's path is the service name; it is JSON only. A service is a param file or a folder, never both.
- The repo needs a `templates/` folder even when every param file names a system template; commit `templates/.gitkeep`.
- `template` names a local template when `templates/<template>/` exists; otherwise it is a template on the platform: a **system template**, or another account's as `<account>/<name>[:<template_id>]`. A misspelled local name therefore passes `specs validate` and fails at upload with "System template … was not found".
- A local template needs `parameter_schema.json` declaring every parameter, each with a `default`. `specs upload` sends the template and each service's parameters, and the platform renders them; commit the `template_id.json` it writes. Keep literal `file_path` references in bodies and schema defaults, and local `logo`/`terms_of_service` in `provider.json`, inside the template directory. Absolute paths, `..` and symlinks leading outside are rejected. For service-specific files, use parameter values, which retain the shared `docs/` lookup. Upload stores the files and sends their URLs. Only code examples and connectivity tests can be `.j2` files, and `file_content` or a computed `file_path` is refused.
- Local templates see the parameters plus `name` and `service_name` (the path) and `provider_name` (its first segment), where the schema declares them. Do not put `name`, `service_name` or `provider_name` in `parameters`: they override the values taken from the path.
- **Jinja that the platform must evaluate goes inside `{% raw %}…{% endraw %}`** in a local template. The template is rendered before the gateway sees it; at that time `{{ params.* }}` and `{{ enrollment.* }}` are undefined and the render fails, and `{{ service_name }}` is replaced by the path:

  ```jinja
  "base_url": "${API_GATEWAY_BASE_URL}/{% raw %}{{ service_name }}{% endraw %}"
  ```

- Local rendering is temporary: `specs` commands render param files, runs, and removes the result. Commit the param file and its `<name>.service.json`, never a rendered folder. `usvc seller specs expand <name>` writes the rendered result to `expanded/` to read; nothing reads it back. To maintain one service by hand instead, `specs expand <name> --inplace` replaces its param file with the folder `specs/<name>/`, keeping its `service_id`. `expand` overwrites nothing that differs without `--force`.
- `usvc seller templates list` and `usvc seller templates show <template>` browse the system templates. `usvc seller specs populate` runs a populator script that rewrites param files from a live source.

Details: [write many services](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/many-services/).

## 6. Test scripts — every service with a channel needs a connectivity test

A listing whose offering has a channel needs an active document of category `connectivity_test`; an external listing (T1), with no channel, needs none. [The exact rules](https://unitysvc-sellers.readthedocs.io/en/latest/reference/documents/#connectivity-tests).

**Prefer a preset.** Unless the seller is trusted or a partner, upload refuses any `code_example` or `connectivity_test` that is not a preset, so a hand-written script only works for those sellers. [Who may write test scripts](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/documents/#who-may-write-test-scripts).

```toml
[documents."Connectivity test"]
"$doc_preset" = "api_connectivity"
```

`usvc_data list` lists the presets, `usvc_data info <preset>` says what one does and which parameters it reads, and `usvc seller specs show <name>` prints the service with presets expanded.

**One script runs in both places.** A `.j2` script is rendered twice: for `specs run-tests` against the upstream, and on the platform against the gateway. Write it for both:

```bash
#!/bin/bash
# connectivity.sh.j2
code=$(curl -s -o /dev/null -w '%{http_code}' \
  -H "Authorization: Bearer ${UNITYSVC_API_KEY}" \
  "{{ service_base_url }}/models")
[ "$code" -lt 400 ]
```

- `{{ service_base_url }}` is the upstream's `base_url` locally and the gateway address on the platform. The key is in the environment as `UNITYSVC_API_KEY` in both; never write a key into the script.
- `{% if local_testing %}` (true only on your machine) wraps what only a direct upstream call needs, such as a model name the gateway would otherwise add.
- The exit code is the verdict: 0 passes, anything else fails. Assert inside the script and print why it failed. `meta.output_contains` is refused.
- Locally, every `${ secrets.NAME }` and `${ customer_secrets.NAME }` reads the environment variable `NAME`.
- A Python script without a `#!` line runs with the Python that `usvc` runs in, so the modules it imports must be installed there.
- Failed local runs leave `failed_*` files whose `.env` holds the upstream key in plain text; delete them and keep them out of git.

Details: [test a service](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/testing/).

## 7. Secrets the platform needs before upload

Upload checks the channel fields (of a channel or one of its servers) whose whole value is one secret reference; upload does not check that a reference inside a longer string names an existing secret.

- **Every such required `${ secrets.NAME }` must exist among the seller's secrets.**
- **Every such required `${ customer_secrets.NAME }` needs a seller secret of the same name**, which stands in for the customer in the platform's tests. A reference with `?? default` is optional and not checked.

**Do not run `usvc seller secrets set NAME` yourself.** Without a terminal it reads the value from standard input, and an empty input stores an empty secret. Ask the user to run it in their own terminal, where it prompts without echo. To set secrets from an agent shell, write a manifest whose values come from environment variables the user has set; an unset or empty variable fails the upload instead of storing an empty value:

```bash
# .env.example (commit it: it holds no values)
ACME_API_KEY="${ACME_API_KEY}"
```

```bash
usvc seller secrets upload .env.example --dry-run
usvc seller secrets upload .env.example
usvc seller secrets list
```

Never put a secret value on the command line or in a file you commit. In the platform's tests, `customer_secrets.NAME` reads the seller's own secret `NAME`, so give it a value the tests can use. [Manage secrets](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/secrets/).

## 8. Common failures

| Symptom | Cause and fix |
|---|---|
| `validate`: "a user access interface is the service's canonical address…", "… is not a gateway address", "the only template a user access interface may use…" | The interface reads an enrollment value, points outside the gateway, or uses another template. Use `${API_GATEWAY_BASE_URL}/{{ service_name }}`; per-enrollment values go in the channel. |
| `validate`: "'<key>' is not supported: …" on a channel | A retired channel key. Do what the message says; [retired keys](https://unitysvc-sellers.readthedocs.io/en/latest/reference/channels/#retired-keys). |
| `validate`: "Enrollment parameters are declared on the listing (user_parameters_schema)…" | A pre-0.3.0 listing. Move the parameters to the reading channel's `params` ([migrating](https://unitysvc-sellers.readthedocs.io/en/latest/reference/migrating-core-030/)). |
| `validate`: "… reads enrollment parameters but declares no params", "required parameter(s) … need a value in … testing_defaults" | Declare `params` on every channel that reads `{{ params.* }}`, and give each required parameter a testing default. |
| `validate`: "Listing name '…' is namespaced, so its first segment must be the provider…" | Make the first segment `provider.name`. |
| `validate`: "listing name … does not match the folder path" | Set `listing.name` to the folder path, or move the folder. |
| a `specs` command: "no 'templates/' directory found above param file" | Add `templates/.gitkeep` and commit it. |
| upload: "Cannot publish: … status is 'draft'" | Set `status = "ready"` in the provider, offering and listing. |
| upload: "Secret '…' referenced at '…' not found" | Have the user set the secret (§7), then upload again. |
| upload: "Customer secret '…' referenced at '…' requires a seller secret with the same name for testing" | Set a seller secret of that name (§7), then upload again. |
| upload: "System template '…' was not found" | The param file's `template` matches no `templates/<name>/` folder. Fix the name, or run `usvc seller templates list`. |
| upload: `[Errno 21] Is a directory` | A Markdown document links to a folder (`[x](../other-service/)`). Upload sends every local file a Markdown link points to; link a file, or write the name as text. |
| upload refuses a test script or code example | The seller is not trusted: use a preset (§6). |
| `specs run-tests` passes, `services run-tests` fails | The upstream works, the gateway path does not: check the interface `base_url`, the channel's `api_key` value ([credentials](https://unitysvc-sellers.readthedocs.io/en/latest/reference/channels/#credentials)), the seller secrets standing in for customer secrets (§7), and that the service was uploaded after the last edit. `usvc seller services show-test-results <name>` has the output. |
| `services run-tests` runs nothing | The service is `active` and unchanged: pass `--include-active`, or `--id`. |
| `services show` / `update` says the name matches several services | Pass `--id <prefix>` from `usvc seller services list <name>`. |
| a Python test fails with `ModuleNotFoundError` locally | Install the module into the environment `usvc` is installed in (§6). |
| a price change with `services update --set-price` does nothing | Those options have no effect. Edit `list_price` in the listing, upload and submit. |

All commands and options: [CLI reference](https://unitysvc-sellers.readthedocs.io/en/latest/reference/cli/).
