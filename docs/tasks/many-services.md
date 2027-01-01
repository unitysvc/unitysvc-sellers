# Write many services

When services share one shape, write the shape once as a **template** and give
each service only its values in a small **param file**. Three ways:

| You have | Use | Who renders the template |
|---|---|---|
| a template the platform offers | [a system template](#system-templates) | the platform, at upload |
| a few services of your own shape | [a local template and param files](#local-templates) | the `specs` commands, on your machine |
| many services from a list (an upstream's models) | [a populator](#populators) that writes the param files | the same |

A repository can mix these with ordinary [service folders](repository.md).

## Param files

A param file is a JSON file under `specs/` with a `parameters` object, and
usually a `template`:

```json
{
  "template": "notes",
  "parameters": {
    "product": "notes-app",
    "summary": "A note-taking app",
    "homepage": "https://example.com"
  }
}
```

- **The path is the service name**: `specs/acme/notes-app.json` is the service
  `acme/notes-app`. Do not put a `name` in it.
- **JSON only.** A `.toml` file is not a param file: it is skipped without a
  message.
- A service is a param file or a folder, not both: `specs/acme/notes-app.json`
  beside `specs/acme/notes-app/` is an error.
- **The repository needs a `templates/` folder** at its root (or at
  `services/templates/`), even when you use only system templates. An empty one
  is enough; commit a placeholder file such as `templates/.gitkeep` so git keeps
  it. Without it, `specs validate` passes but the other `specs` commands stop
  with "no 'templates/' directory found".

### Local or system: decided by a folder

A param file's `template` names a local template when the folder
`templates/<template>/` exists; with no `template` key the folder is `templates/`
itself. Otherwise the name is taken as a system template.

So a misspelled local template name is read as a system template. `specs
validate` passes it, since it cannot check a system template offline, and the
mistake shows only at upload ("System template ... was not found"). After
renaming a template folder, check that `specs list services` still shows every
service: a param file read as a system template is not listed.

### `service.json` for a param file

Upload writes the service id to `<name>.service.json` beside the param file
(`specs/acme/notes-app.service.json`). Commit it, as you would a folder's
`service.json`: later uploads update that service. How the name and the id
decide which service an upload changes: [service.json](publish.md#servicejson).

### Corrections that survive regeneration

A file `<name>.override.json` beside a param file is merged over it whenever the
param file is read: objects merge key by key, other values replace. A populator
rewrites the param file but never the override, so a hand correction lasts:

```json
{
  "parameters": {
    "summary": "A note-taking app for teams"
  }
}
```

An override file without its param file is an error, so a misspelled name does
not go unnoticed.

## System templates

The platform offers templates for common services. Look one up, then write its
parameters:

```bash
usvc seller templates list
usvc seller templates show <template>
```

`templates show` lists each parameter, its type and whether it is required. A
secret parameter takes the name of one of your [secrets](secrets.md),
never the value. The `template` value is the template's name (or its id, or an
unambiguous start of the id).

The platform renders the service at upload; your machine never has the template.
So `specs validate` checks only the file's shape (`template` present,
`parameters` an object), and `specs run-tests` does not run on it. To see what
the platform would make of it, without creating anything:

```bash
usvc seller specs expand acme/chat
```

This writes `expanded/acme/chat/` and needs your API key. Upload it like any
other service ([publish](publish.md#upload)):

```bash
usvc seller specs upload acme/chat
```

A member of a pooled service is a system-template param file under
`member-services/` instead of `specs/`: see
[join a pooled service](../recipes/platform-member.md).

## Local templates

A local template is a folder under `templates/`:

```text
templates/notes/
├── provider.json          # copied into every service as it is
├── offering.json.j2       # rendered with Jinja2
├── listing.json.j2
└── parameter_schema.json  # every parameter, each with a default
```

- `provider.json` is plain JSON, not a template. Without it the rendered
  services have no provider file and fail validation.
- `offering.json.j2` and `listing.json.j2` must render to JSON.
- `parameter_schema.json` is required. See [template rules](#template-rules).
- A template on the platform attaches no files: take documents from
  `$doc_preset` / `$file_preset`, or give an `external_url`. A local template
  that does attach files is not refused. Its services are uploaded as direct
  JSON, with no link to the template, so the rules above do not apply to it.
  `specs validate` warns, and checks the expanded specs and their files.

The templates see the param file's `parameters`, plus `service_name` (the path,
`acme/notes-app`) and `provider_name` (its first segment, `acme`). Set the listing
name from `service_name`, so the name always matches the path:

=== "offering.json.j2"

    ```jinja
    {
      "name": "{{ product }}",
      "summary": "{{ summary }}",
      "description": "Sign up and pay at the app's own site.",
      "details": {"links": {"homepage": "{{ homepage }}"}},
      "status": "ready",
      "time_created": "2026-12-17T00:00:00Z"
    }
    ```

=== "listing.json.j2"

    ```jinja
    {
      "name": "{{ service_name }}",
      "status": "ready",
      "time_created": "2026-12-17T00:00:00Z"
    }
    ```

=== "parameter_schema.json"

    ```json
    {
      "type": "object",
      "properties": {
        "homepage": {"type": "string", "default": "https://example.com"},
        "product": {"type": "string", "default": "notes-app"},
        "service_name": {"type": "string", "default": "acme/notes-app"},
        "summary": {"type": "string", "default": "A note-taking app"}
      }
    }
    ```

With one template only, its files can sit in `templates/` itself and param files
leave out `template`. With several, give each its own folder and name it in each
param file.

### Template rules

`specs validate` checks local templates as the platform renders them:

- `parameter_schema.json` declares every parameter the param files send,
  including `name`, `service_name` or `provider_name` if the template reads
  them, and gives each a `default`. The template must render into valid files
  from the defaults alone.
- The Jinja is limited to output, `{% if %}`, `{% set %}`, conditional
  expressions, comparisons, `and`/`or`/`not`, attribute and item access,
  literals and `~`; the filters `tojson`, `default`, `length`, `lower`, `upper`,
  `trim`, `slugify`, `replace`, `string` and `merge` (`a | merge(b)` unites two
  mappings); and string methods such as `split`, `strip`, `startswith` and
  `endswith`. Loops, macros, includes, arithmetic and other calls are refused.
- A variable that is not set is an error, not an empty string.
- No rendered file may contain `file_path` or `file_content`.
- All services of one template have the same `service_type`.

Rendering happens in a temporary copy of the repository each time a `specs`
command runs; nothing rendered is written to your tree. The commands work on
param files as on folders:

```bash
usvc seller specs validate
usvc seller specs run-tests acme/notes-app
usvc seller specs upload acme/notes-app
```

To read what a param file renders to, write it out with `specs expand`. The
result goes to `expanded/<name>/`, which no command reads back, so it may go
stale:

```bash
usvc seller specs expand acme/notes-app
```

`specs format` formats the param files, not what they render to.

## Populators

A populator is a script that writes the param files, so a catalog follows its
source: the models an upstream serves, rows of a spreadsheet. Declare it in
`templates/config.json` (or `config.json` at the repository root):

```json
{
  "services_populator": {
    "command": ["scripts/update_params.py"],
    "requirements": ["httpx"],
    "envs": {"REGION": "eu"}
  }
}
```

`usvc seller specs populate` installs `requirements` (with `uv pip`, else
`pip`), sets `envs`, runs `python3` with `command` from the repository root, and
then formats the repository. `--dry-run` prints what it would run.

The script yields one dict per service, with `service_name` and the template's
parameters, to `write_params_from_iterator`:

```python
from unitysvc_sellers.params_render import write_params_from_iterator

PRODUCTS = [
    ("notes-app", "A note-taking app"),
    ("tasks-app", "A to-do list app"),
]


def services():
    for product, summary in PRODUCTS:
        yield {
            "service_name": f"acme/{product}",
            "product": product,
            "summary": summary,
            "homepage": "https://example.com",
        }


write_params_from_iterator(services(), "specs", template="notes")
```

On each run it:

- writes `specs/<service_name>.json`; `service_name` must be usable as a path
  as it is, or the run stops;
- keeps a committed value where the new one is `None`, so a failed lookup does
  not erase it;
- sets `parameters.status` to `deprecated` in every committed param file the
  script did not yield. That reaches the service only if your offering and
  listing templates use the parameter, for example
  `"status": "{{ status | default('ready') }}"`;
- refuses to deprecate everything: if the script yields none of the committed
  services, the run fails, since that looks like a broken source, not a retired
  catalog.

`write_params_from_iterator(..., deprecate_missing=False)` leaves services the
script did not yield alone. A script can instead write full service folders,
with `unitysvc_sellers.template_populate.populate_from_iterator(iterator,
templates_dir, output_dir)`; the folders are then committed and reviewed as
written.

Review the populator's changes like any other change before uploading them.

## Links

- [Set up a repository](repository.md): the folder layout.
- [Parameters](../reference/parameters.md): parameters a channel reads from an
  enrollment, which are not template parameters.
