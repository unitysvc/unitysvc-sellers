# Seller Docs Rewrite Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the seller docs with pages organized as choose / recipe / task / look up, where every command, example and field table is checked against source code.

**Architecture:** Small Python checkers in `scripts/docs_tools/`, run as pytest tests, hold the docs to the code. Real spec files under `docs/examples/` feed both the recipe pages and the element map. Seven phases, one PR each.

**Tech Stack:** MkDocs Material, mkdocstrings, mkdocs-redirects, Typer/Click introspection, pydantic models from unitysvc-core, pytest, respx.

**Spec:** `docs/superpowers/specs/2026-12-17-docs-reorg-design.md` (read its "Revised after approval" first).

## Global Constraints

- **Source code is the truth.** No existing page, skill or platform topic is evidence for a fact. Find it in code or a `--help` output, or leave it out.
- Baseline: unitysvc-sellers 0.3.30 (f5b7f08), unitysvc-core 0.3.28 (3cb7109), unitysvc caf4960. Re-fetch `origin/main` before each phase and re-check the facts that phase states.
- No change to spec format, CLI behaviour or platform behaviour.
- Commands are spelled `usvc seller …`; `usvc_seller` is mentioned once as the compatibility name.
- Only shipped behaviour in user pages; proposals go to `docs/dev-notes/`.
- T1–T7 (from the seller docs) name typical uses of platform features, not types in code. Which features make a pattern follows the seller docs; how they are specified follows code.
- One home per fact. A page that replaces text deletes it in the same PR.
- A moved page gets an `mkdocs-redirects` entry in the same PR.
- Run tests with `env -u COLUMNS pytest` (a narrow `COLUMNS` breaks a table test). Baseline: 852 passed, `mkdocs build --strict` exits 0.

## Review Focus

1. A documented command written with `[--opt VALUE]`, a `\` continuation or inside a table cell: the checker must still parse it (Task 1).
2. A seller's spec passes `specs validate` but upload or submit refuses it: the examples must not (Task 6).
3. A seller copies only the JSON tab's folder into an empty repo: it must validate by itself (Task 7).
4. A standard seller copies an example with a custom test script: only the T5–T7 examples may have one, and their pages say who can publish them (Task 7).
5. A reader follows an old unitysvc.com link with an anchor: it must still land (Task 3).

---

## Phase 1: checks and quick fixes (PR 1)

### Task 1: Command checker

**Files:** Create `scripts/docs_tools/__init__.py`, `scripts/docs_tools/commands.py`, `tests/test_docs_commands.py`. Modify `pyproject.toml` (`[tool.pytest.ini_options]`: add `pythonpath = ["scripts"]`). Commit the spec and this plan first.

**Interfaces:** Produces `Finding(path: Path, line: int, kind: Literal["command","option"], token: str, text: str)`; `check_text(text: str, path: Path, root: click.Command) -> list[Finding]`; `check_repo(repo: Path) -> list[Finding]` over `README.md`, `docs/**/*.md`, `skills/**/*.md`, skipping `docs/superpowers/`, `docs/dev-notes/` and the generated `cli-reference.md`.

The root is `typer.main.get_command(unitysvc_sellers.cli.app)`. Recognize `usvc seller` and `usvc_seller`. A command ends at a backtick, a newline without `\`, `#`, `;`, `&`, or a `|` outside `[...]`; tokens inside brackets are checked too. A line followed by `<!-- command-check: ignore -->` on the line above is skipped.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("text,token", [
    ("usvc seller services activate --local-ids", "activate"),
    ("usvc seller specs upload --type groups", "--type"),
    ("usvc seller specs upload \\\n  --dryrun", "--dryrun"),
    ("`usvc seller secrets set NAME [--value V | --value-file P]`", "--value-file"),
    ("| x | `usvc seller secrets create NAME` |", "create"),
    ("usvc_seller params instantiate x", "params"),
])
def test_flags_unknown(text, token): assert token in [f.token for f in check_text(text, P, ROOT)]

@pytest.mark.parametrize("text", [
    "usvc seller specs upload 'acme/*' --submit", "the `usvc seller` CLI",
    "<!-- command-check: ignore -->\nThe old `usvc seller groups refresh` is gone",
])
def test_accepts(text): assert check_text(text, P, ROOT) == []

def test_repo_docs_use_only_real_commands(): assert check_repo(REPO) == []
```

- [ ] **Step 2:** `env -u COLUMNS pytest tests/test_docs_commands.py -v` → import error.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Rerun → all pass except `test_repo_docs_use_only_real_commands` (at least 14 findings).

### Task 2: Fix the wrong commands

**Files:** Modify the files the checker lists. Also `unitysvc/frontend/content/topics/service-template.md` (separate PR in `unitysvc`).

| Wrong | Replacement |
|---|---|
| `specs upload -t services` | `specs upload` |
| `specs upload -t promotions` / `--type groups` | `promotions upload` / `groups upload` (neither has a dry run) |
| `specs upload --name X` | `specs upload X` |
| `services activate --local-ids` | delete the line |
| `secrets create NAME --value-stdin` | `printf %s "$VALUE" \| usvc seller secrets set NAME` |
| `--value-file`, `--value-stdin` | remove; `secrets set` takes `--value`, piped stdin or a prompt |
| `params instantiate NAME` | a param file `specs/<provider>/<name>.json`, then `specs upload <provider>/<name> --submit` |
| `params list` / `show` | `templates list` / `templates show` |
| README `groups refresh` (deliberate mention) | add the ignore comment |

A repo with any param file also needs a `templates/` directory, even for system templates (`params_render.py:138-145`); say so where the param file is introduced.

- [ ] **Step 1:** Apply the table. `pytest tests/test_docs_commands.py` → PASS.
- [ ] **Step 2:** Commit `docs: remove commands that do not exist` (Tasks 1 and 2).

### Task 3: Build and link checks

**Files:** Create `scripts/docs_tools/inbound.py`, `scripts/docs_tools/inbound_links.txt`, `tests/test_docs_inbound.py`. Modify `.github/workflows/ci.yml` (docs-check), `mkdocs.yml`.

**Interfaces:** `missing(site_dir: Path, links: list[str]) -> list[str]`, where a link is `path/` or `path/#anchor`; CLI `python scripts/docs_tools/inbound.py SITE_DIR` exits 1 and prints each missing link.

`inbound_links.txt`: `exports-and-dependencies/`, `guides/author-specs/`, `guides/operate-services/`, `guides/container-services/`, `guides/container-services/#persistent-storage`, `cli-reference/`, `pricing/`, `file-schemas/`, and `file-schemas/#` + each of `schema-offering_v1`, `schema-listing_v1`, `schema-provider_v1`, `upstream-access-config`, `canonical-user-access-interfaces`, `external-apps`.

- [ ] **Step 1:** Test `missing()` on a temporary site: a present page and anchor → `[]`; an absent anchor → that link.
- [ ] **Step 2:** Implement; it reads `<site>/<path>/index.html` and looks for `id="<anchor>"`.
- [ ] **Step 3:** In CI replace `mkdocs build --strict 2>&1 | grep -v "^INFO" || true` with `mkdocs build --strict -d site` then `python scripts/docs_tools/inbound.py site`. In `mkdocs.yml` add `exclude_docs:` for `superpowers/`.
- [ ] **Step 4:** Run both commands locally → exit 0. Commit `ci: fail on broken docs builds and inbound links`.

---

## Phase 2: examples, element map, skeleton (PR 2)

### Task 4: Minimal examples for each pattern

**Files:** Create `docs/examples/<recipe>/specs/<provider>/<service>/{provider,offering,listing}.toml` and referenced files, `tests/test_docs_examples.py`.

One folder per row; `<recipe>` is the recipe page name.

| Folder | Pattern | Minimum beyond the three required-field sets |
|---|---|---|
| `external-listing` | T1 | offering `details.links.homepage`; no channel, interface or `list_price` |
| `metered-gateway` (two services: your key, customer's key) | T2 | channel `base_url` + `api_key` (`${ secrets.X }` / `${ customer_secrets.X }`), listing `user_access_interfaces`, `api_connectivity` preset |
| `per-customer-gateway` | T3 | channel reading `{{ params.folder }}`, `params.schema`, `params.testing_defaults`, interface, test |
| `hosted-app` | T4 | channel `access_method = "container"` + `resources`, offering `instance_spec` + compose file |
| `me-services-app` | T5 | channel with `customer_access_requests` (`object`, `permissions`, `required`, `justification`), no servers, no interface, custom connectivity script |
| `billed-app` | T6 | T5 with a `service:bill` request, listing `list_price`, offering `payout_price`, enrollment policy |
| `human-services` | T7 | T6 with a `resource:room` request (`options = "kind=…"`, no limits) |

Get each request's `permissions` from the target service's published exports: `specs validate` does not check them, upload does.

Notes: `time_created` is a quoted string; all three files set `status = "ready"`; an `llm` offering needs integer `context_length` and `parameter_count` in TOML, so avoid `service_type = "llm"` here.

The T5–T7 script runs in platform mode with `UNITYSVC_API_KEY`, `UNITYSVC_API_URL`, `UNITYSVC_ENROLLMENT_ID` and no `SERVICE_BASE_URL`; exit 0 is the only pass. It checks what the service provides (the example: its app URL answers) and exits non-zero otherwise.

- [ ] **Step 1:** Test: for each folder `specs validate <folder>` exits 0; each T5–T7 script exits non-zero against an unreachable URL.
- [ ] **Step 2:** Write the examples; run → PASS. Commit `docs: add a validated example per pattern`.

### Task 5: Publish rules

**Files:** Create `scripts/docs_tools/publish_rules.py`, `tests/test_docs_publish_rules.py`.

**Interfaces:** `publish_errors(specs_root: Path) -> list[str]`, the rules `validate` misses (backend paths under `unitysvc/backend/app`):

| Rule | Backend source |
|---|---|
| `status` is not `draft` in all three files | `workers/ingest_tasks/service.py:867-887` |
| a gateway channel needs `user_access_interfaces` | `crud/service.py` `_validate_channel_tests` |
| a `me_bound` channel without endpoint needs a connectivity test (or one naming it in `meta.channels`) | same |
| a container channel is not mixed with others | same |
| a channel-keyed `list_price` names only real channels | `crud/service.py` `_validate_list_price_channels` |

"Without endpoint" means no `base_url`, `host`, `bucket` or `s3_endpoint` on the channel or its `servers`.

- [ ] **Step 1:** One test per rule: copy the matching example, break that one thing, assert exactly one error naming it. Plus `test_examples_are_publishable`: every folder returns `[]`.
- [ ] **Step 2:** Run → fail. Implement. Run → PASS. Commit.

### Task 6: Element map

**Files:** Create `docs/element-map.yaml`, `scripts/docs_tools/element_map.py`, `docs/choose/element-map.md` (generated), `tests/test_docs_element_map.py`.

**Interfaces:** Columns, in order: `t1`, `t2`, `t2_customer_key`, `t3`, `t4`, `t5`, `t6`, `t7` (`t2_customer_key` renders as a T2 variant); `EXAMPLES: dict[str, Path]` maps each to its service folder. `load_map(path) -> ElementMap`; `render(map) -> str`. YAML:

```yaml
elements:
  - path: listing.user_access_interfaces
    reference: reference/interfaces.md
    cells:
      t1: {state: not_allowed, source: "core validator.py:851", probe: {gateway: {base_url: "${API_GATEWAY_BASE_URL}/x"}}}
      t2: {state: required, source: "backend crud/service.py:750", publish_only: true}
```

`state` is `required` | `typical` | `optional` | `not_allowed`; `typical` means the pattern's example sets it but code does not demand it (for example `list_price` in T6). The page opens with the spec's pattern-features table, then the rows. Rows: every field of ProviderV1, OfferingV1 and ListingV1, plus `channel.base_url`, `channel.api_key`, `channel.params`, `channel.customer_access_requests`, `channel.resources`.

- [ ] **Step 1: Write the tests** (they make the map prove itself against code)

```python
@pytest.mark.parametrize("element,column,cell", CELLS)
def test_cell_matches_code(element, column, cell, tmp_path):
    repo = copy_example(EXAMPLES[column], tmp_path)
    if cell.state == "not_allowed":
        set_path(repo, element.path, cell.probe); assert errors(repo)
    else:
        remove_path(repo, element.path)          # no-op if absent
        assert bool(errors(repo)) == (cell.state == "required")

def test_every_model_field_has_a_row(): ...
def test_page_is_fresh(): assert PAGE.read_text() == render(load_map(YAML))
```

`errors(repo)` = `specs validate` failures + `publish_errors`.

- [ ] **Step 2:** Run → fail. Implement, fill the YAML; where a test disagrees with a cell, the code wins.
- [ ] **Step 3:** PASS. Commit.

### Task 7: JSON copies and labels

**Files:** Create `scripts/docs_tools/examples.py`, `tests/test_docs_json_examples.py`, generated `docs/examples/<recipe>/json/specs/…`.

**Interfaces:** `sync_json(examples_root: Path, *, check: bool) -> list[Path]` (files that were or would be rewritten; TOML converted with `unitysvc_sellers.utils.dump_canonical_json`, other referenced files copied). `label_errors(folder: Path, column: str, map) -> list[str]`: every key or table line in a TOML example whose path has a map row carries `# required`, `# typical` or `# optional` (optionally followed by ` (n)`), matching the map.

- [ ] **Step 1:** Tests: `sync_json(root, check=True) == []`; each JSON service folder copied **alone** into an empty directory validates; `label_errors` is `[]`; a flipped label is reported; only the T5–T7 examples have a script document without `$doc_preset`.
- [ ] **Step 2:** Run → fail. Implement, add labels, generate. PASS. Commit.

### Task 8: Skeleton and chooser

**Files:** Modify `mkdocs.yml`, `pyproject.toml` (`docs` extra: `mkdocs-redirects`). Create `docs/choose/service-models.md`, `scripts/docs_tools/cartoons.py`.

Add nav sections Get Started, Choose, Recipes, Tasks, Reference, Python SDK (existing pages stay listed until replaced); plugin `redirects`; feature `content.tabs.link`; `pymdownx.snippets: {check_paths: true}`; `exclude_docs` for `examples/**/*.md`.

Chooser: nine images from `https://unitysvc.com/docs/service-models/<name>.svg` (`t1-ads-only`, `t2-metered-gateway`, `t2-byok`, `t2-byoe`, `t3-per-customer-gateway`, `t4-hosted-app`, `t5-off-gateway-app`, `t6-own-app-billed-here`, `t7-human-services`), each with alt text, one "Write this if…" line and a link to `https://unitysvc.com/docs?audience=seller&topic=seller` (check the URL form in the frontend router). Each cartoon's recipe link (the folder name of its pattern) is added in Task 12.

- [ ] **Step 1:** `cartoons.py` exits 1 unless every image URL in the page returns 200 `image/svg+xml`; add it as a CI step.
- [ ] **Step 2:** `mkdocs build --strict`, inbound check, `cartoons.py` → exit 0. Commit.

### Task 9 (phase 2a, `unitysvc` PR): platform topics receive what the SDK will drop

**Files:** Modify `frontend/content/topics/seller.md`, `invoices-payouts.md`, `service.md`.

Move in: developer accounts, invoices and payouts, the status list (`draft, pending, review, active, rejected, suspended, deprecated`; who moves each is in the backend: `models/base.py:554`, `api/routes/seller/services/`, `api/routes/admin/service.py`). Check every sentence against code; also correct the topics where they disagree (connectivity test for `me_bound`, custom scripts need trusted or partner, no `external` channel type).

- [ ] Edit, build the frontend, open the PR. It must deploy before Phase 5.

---

## Phase 3: field descriptions (PR in `unitysvc-core`)

### Task 10: Describe every field

**Files:** Modify `unitysvc-core/src/unitysvc_core/models/*.py`; create `tests/test_field_descriptions.py`; bump the version and release.

- [ ] **Step 1:**

```python
@pytest.mark.parametrize("model", all_spec_models())   # BaseModel subclasses in provider_v1, offering_v1, listing_v1,
def test_fields_are_described(model):                  # offering_data, listing_data, provider_data, channel, pricing,
    assert [n for n, f in model.model_fields.items() if not f.description] == []   # documents, service_group_data
```

- [ ] **Step 2:** Run → fails (about 124 of 387 fields). Write each description from the code that reads the field; regenerate `schema/*.json` if the repo's script does so; full tests PASS.
- [ ] **Step 3:** PR, release, then raise `unitysvc-core>=` in `unitysvc-sellers/pyproject.toml`.

---

## Phase 4: reference (PR 4)

### Task 11: Generated tables and reference pages

**Files:** Create `scripts/docs_tools/reference.py`, `tests/test_docs_reference.py`, `docs/reference/{provider,offering,listing,channels,interfaces,pricing,documents,parameters,exports,service-group,names}.md`, `docs/sdk/reference.md`. Move `cli-reference.md` → `reference/cli.md` (update `generate_cli_reference.sh` and the CI diff path).

**Interfaces:** `render_fields(model: type[BaseModel]) -> str` (Field | Type | Required | Default | Description); `sync_reference(docs: Path, *, check: bool) -> list[Path]` fills `<!-- fields:ModelName -->…<!-- /fields -->`.

- [ ] **Step 1:** Tests: tables are fresh; every spec model appears in exactly one marker; every name in `unitysvc_sellers.__all__` that is a class or function, the wrapper and list classes (`Service`, `ServiceList`, `Promotion`, `PromotionList`, `Group`, `GroupList`, and the async `AsyncService`, `AsyncServiceList`, `AsyncPromotion`, `AsyncPromotionList`, `AsyncGroup`, `AsyncGroupList`) and every `Client` namespace class has a `:::` entry in `sdk/reference.md`.
- [ ] **Step 2:** Implement and write the prose: only rules the model cannot express, each cited from code (the cross-field rules in `validator.py`; names in `models/validators.py`; `params` in `parameter_usage.py`). State that channel `type` (`unbound`, `secret_bound`, `enrollable`, `me_bound`) is normally derived, that a seller may declare `enrollable` (`models/channel.py:313` in core), and that there is no `external` type.
- [ ] **Step 3:** `file-schemas.md` becomes a stub keeping the anchors listed in `inbound_links.txt`. Delete `pricing.md`, `naming-conventions.md`, `exports-and-dependencies.md`, the tech note and `sdk-reference.md`; add redirects. The pages and anchors that `README.md` and `skills/` link to (listed in `inbound_links.txt`) are inbound too: each must still resolve. All checks PASS. Commit.

---

## Phase 5: recipes (PR 5)

### Task 12: Eight recipe pages

**Files:** Create `docs/recipes/{external-listing,metered-gateway,per-customer-gateway,hosted-app,me-services-app,billed-app,human-services,platform-member}.md`; modify the chooser and `tests/test_docs_examples.py`. Also create `docs/examples/platform-member/` (a JSON param file under `specs/member-services/` and an empty-but-present `templates/` directory), which `specs validate` must accept.

Page order: who it is for (two lines, topic link); which platform features the pattern uses, and that it is a typical use rather than a type; files; each spec file in two tabs, TOML first, both via `--8<--` snippet, numbered annotations linking to reference anchors; what to change; how to test; links. No field explanations.

Facts each page must state: `metered-gateway` — customer key and customer endpoint are both `secret_bound`; a `${ customer_secrets.X }` without `??` needs a same-named seller secret for testing. `me-services-app`, `billed-app`, `human-services` — only trusted or partner sellers can publish them today; a T5 app that requests no access is specified like T1. `hosted-app` — the price floor is checked at upload, not by `validate`. `platform-member` — JSON only (`.toml` param files are ignored); `validate` does not check that the template exists or that parameters fit it, so run `usvc seller templates show <name>` first.

- [ ] **Step 1:** Test: each of the seven folder-based pages includes every TOML and JSON spec file of its example.
- [ ] **Step 2:** Write the pages; check one annotated snippet renders in a browser before writing the rest.
- [ ] **Step 3:** Delete `service-types.md`, `guides/choose-a-service-model.md` (move its §6–7 to `dev-notes/`), `guides/container-services.md` (leave a stub with `#persistent-storage`), `guides/platform-service-members.md`; add redirects. Checks PASS. Commit.

---

## Phase 6: task pages and SDK guide (PR 6)

### Task 13: Task pages

**Files:** Create `docs/quickstart.md`, `docs/tasks/{repository,many-services,secrets,documents,testing,publish,operate,catalog-extras,rooms,publish-platform-services}.md`; shorten `index.md` and `README.md`; delete the pages they replace (spec table "Where current content goes") and add redirects.

Each page is written from the commands and code in this table, not from the page it replaces.

| Page | Source | Must state |
|---|---|---|
| repository | `specs_layout.py`, `utils.py` | folder = `listing.name`; `./specs` else `./services/specs`; one format per file; `format` does not check TOML syntax |
| many-services | `params_render.py`, `upload.py:225-290`, `populate.py` | JSON only; local vs system template is decided by whether the directory exists, so a typo passes `validate` |
| secrets | `commands/secrets.py` | manifest syntax; no default manifest file |
| documents | `preset_cache.py`, `upload.py:331` | which documents are rendered client-side; the script trust rule |
| testing | `example.py`, `commands/tests.py` | failed runs leave `failed_*.env` holding the upstream key; upload is **not** gated by local results, whatever the output says |
| publish | `_cli_upload.py`, `state.py`, `since.py` | `upload` does not run `validate`; the publish rules of Task 5; `service.json` is committed |
| operate | `commands/services.py` | statuses each command accepts |
| catalog-extras | `upload.py:1386-1460` | `validate` does not check promotions or groups |
| rooms | `commands/rooms.py` | |
| publish-platform-services | `platform_services.py`; backend `api/routes/seller/platform_services.py:88-106` | who may publish |

- [ ] One commit per page; `pytest` and both build checks PASS after each.

### Task 14: SDK guide

**Files:** Create `docs/sdk/guide.md`, `docs/sdk-examples/{list_services,submit,upload_catalog,groups,promotions,secrets,rooms,errors,async_list}.py`, `tests/test_docs_sdk_examples.py`. Modify CI typecheck (add `mypy docs/sdk-examples`). Delete `sdk-guide.md`; add redirect.

**Interfaces:** each example defines `def main(client: Client) -> None` (`async_list`: `async def main(client: AsyncClient) -> None`).

State: only `Service`, `Group`, `Promotion` and their async forms `AsyncService`, `AsyncGroup`, `AsyncPromotion` are wrappers with methods (lists: `ServiceList`, `GroupList`, `PromotionList`, `AsyncServiceList`, `AsyncGroupList`, `AsyncPromotionList`); other namespaces return plain models; `AsyncClient` has no `upload`, `upload_file`, `upload_promotions` or `upload_groups`, but `AsyncClient.services.upload` and `.upload_platform_service` exist; `secrets` has `list`, `get`, `set`, `delete`. End with "REST API" linking `https://seller.unitysvc.com/docs` and `/redoc`.

- [ ] **Step 1:** Test: run each `main` with a client whose HTTP calls are mocked by respx, payloads built from `unitysvc_sellers._generated` models; an unmocked request fails the test.
- [ ] **Step 2:** Write examples and page. mypy and tests PASS. Commit.

---

## Phase 7: links and skill

### Task 15

- [ ] Rewrite `skills/writing-unitysvc-services/SKILL.md`: keep pipeline, rules and failure modes checked against code; replace copied reference with links; fix `localtesting` → `local_testing`. Move `claude-code-skill.md` to `reference/`. Commit.
- [ ] In `unitysvc`, repoint every `unitysvc-sellers.readthedocs.io` link (`grep -rn unitysvc-sellers.readthedocs.io frontend/content`); PR.
- [ ] After that deploys: delete the two stubs, update `inbound_links.txt`, run all checks, commit.

---

## Follow-ups to file, not to do here

The five items under "Code issues found" in the spec.
