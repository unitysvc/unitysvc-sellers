# Write many services

When services share one shape, write the shape once as a **template** and give
each service only its values in a small **param file**. Three ways:

| You have | Use | Who renders the template |
|---|---|---|
| a template the platform offers | [a system template](#system-templates) | the platform, at upload |
| a few services of your own shape | [a local template and param files](#local-templates) | the platform, at upload; the `specs` commands preview it on your machine |
| many services from a list (an upstream's models) | [a populator](#populators) that writes the param files | as for the template they use |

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
itself. Otherwise the name is taken as a template on the platform: a system
template, or [another account's](#templates-of-other-accounts).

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

## Templates of other accounts

A template another account published is named by account and template:

```json
{"template": "acme/llm", "parameters": {"model": "notes-1"}}
```

`acme/llm` is the newest active version at upload. `acme/llm:<template_id>`
keeps one version. A template decides what the service contains, including
upstream URLs and which of **your** secrets it reads, so pin a version unless
you trust the publisher with that. With `--state`, a newer version of an
unpinned name sends the service again; `--since` compares only your repository,
so it does not see one.

## Local templates

A local template is a folder under `templates/`:

```text
templates/notes/
├── provider.json          # the provider of every service
├── offering.json.j2       # rendered with Jinja2
├── listing.json.j2
├── parameter_schema.json  # every parameter, each with a default
└── template_id.json       # written by upload; commit it
```

- `offering.json.j2` and `listing.json.j2` must render to JSON.
- `parameter_schema.json` is required: a JSON Schema whose `properties`
  declare every parameter the template takes, each with a `default`. A param
  file may not send a parameter it does not declare. See
  [template rules](#template-rules).
- The template and the param files can name [local files](#local-files).


The templates see the param file's `parameters`. The path gives `name` and
`service_name` (`acme/notes-app`) and `provider_name` (its first segment,
`acme`); upload sends those the schema declares. Set the listing name from
`service_name`, so the name always matches the path:

=== "parameter_schema.json"

    ```json
    {
      "type": "object",
      "properties": {
        "product": {"type": "string", "default": "product"},
        "summary": {"type": "string", "default": "An app"},
        "homepage": {"type": "string", "default": "https://example.com"},
        "service_name": {"type": "string", "default": "acme/app"}
      }
    }
    ```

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
- A local file is named only as [described below](#local-files); no rendered
  file may contain `file_content`, or a `file_path` that Jinja computed.
- All services of one template have the same `service_type`.

Rendering happens in a temporary copy of the repository each time a `specs`
command runs; nothing rendered is written to your tree. The commands work on
param files as on folders:

```bash
usvc seller specs validate
usvc seller specs run-tests acme/notes-app
usvc seller specs upload acme/notes-app
```

### What upload does

`specs upload` sends the template once, then each service's template id and
parameters (the override merged in). The platform renders the service and keeps
the parameters. It checks the template first, with the defaults only, and
refuses one it cannot render: the platform's template language has no loops,
macros or includes, and a missing variable is an error.

- The template is yours, named after its folder (`default` for `templates/`
  itself, unless its `template_id.json` has a `name`).
- Changed content is a new version; identical content reuses the existing one.
  Commit `template_id.json`. Only an upload to production replaces an id already
  in it.
- A service uploaded without its files (`--no-source`, or a version before
  0.3.38) moves to the template on its next upload and keeps its id. One whose
  files the platform stores is refused.
- After a new version, upload every service that uses it. An upload of only some
  of them warns about your services left on an older version.

### Local files

A template on the platform holds no files. `specs upload` stores each local
file you name, once per content, and sends its URL (`external_url`) instead.
Your repository is not changed: it keeps the local paths, and the other `specs`
commands read the files.

**Shared template files** live in the template directory or its subdirectories.
Use a literal `"file_path": "assets/usage.md"` in a template body or a document
inside a `parameter_schema.json` default. A local `logo` or `terms_of_service`
in `provider.json` follows the same rule and becomes a document. Absolute paths,
`..` components and symlinks that lead outside the template directory are
rejected. There is no fallback to the repository’s `docs/` directory.

Upload prepares these files once per template. Editing a referenced file
changes the template version and the fingerprints of all its services.

**Service-specific files** belong in the param file’s `parameters`, for example
a document with `"file_path": "../../docs/check.sh.j2"`. A bare name refers to
the template folder. For paths containing `/`, upload looks up the basename in
`docs/` beside `specs/`, then resolves the path from the service’s folder
(`specs/<name>/`). The file must stay inside the repository.

These are refused, by `specs validate` and by `specs upload`:

- a `file_path` built with Jinja in a body, and any `file_content`;
- a local `logo`, `terms_of_service` or `instance_spec` in `offering.json.j2`,
  `listing.json.j2` or a parameter: declare it under `documents` with a
  `file_path`;
- a `.j2` file in a document other than a code example or connectivity test
  (the platform renders no other), or one that reads enrollment parameters
  (it would have to be sent inline);
- a local file given to a `$doc_preset` or `$file_preset`.

A service that was uploaded without its files (by a version before 0.3.38, or
with `--no-source`) moves to the template on its next upload and keeps its id.
One whose [files the platform stores](publish.md#your-files-are-kept-spec-zips)
is refused.

Every other `specs` command renders the templates on your machine, in a
temporary copy of the repository; nothing rendered is written to your tree.

To read what a param file renders to, write it out with `specs expand`. The
result goes to `expanded/<name>/`, which no command reads back, so it may go
stale:

```bash
usvc seller specs expand acme/notes-app
```

`expand` overwrites nothing without `--force`: it lists what it would replace
and stops. It refuses, with or without `--force`, to write into `specs/`,
through a symlink, or where it would hide a service. A file that already holds what would be written
(ignoring `time_created`) is left as it is, and files that `expand` does not
write are never removed. So after a template change, use `--force`, and delete
the folder first if you want no leftovers.

`specs format` formats the param files, not what they render to.

## Leave a template

To maintain one service by hand from now on, expand its param file in place:

```bash
usvc seller specs expand acme/notes-app --inplace
usvc seller specs validate
usvc seller specs upload
```

`specs/acme/notes-app.json` becomes the folder `specs/acme/notes-app/`, with
`provider.json`, `offering.json`, `listing.json` and the files they name. The
override file is merged in, and `notes-app.service.json` becomes the folder's
`service.json`, so the upload updates the same service. Document presets stay
as references. The param file and the override are removed. If the template
gives the service a name other than the param file's path, the folder takes the
service's name.

Nothing is changed when the service does not render or validate.

Anything in the way stops the command, which lists it:

- a file in `specs/acme/notes-app/` that differs from what would be written,
  including `service.json` (a file that is already the same is left as it is);
- the same service written another way under `specs/`: a `.spec.zip`, another
  folder or another param file.

`--force` overwrites those files and removes those other layouts. Removing the
param file and override and moving `service.json` need no `--force`. Other files
in an existing folder stay; you are warned if they change what is uploaded.

Refused, also with `--force`:

- a member of a pooled service, which must come from the pooled service's
  template;
- the same service written under `member-services/` or `pooled-services/`;
- a path through a symlink, including a linked `specs/` or `services/`
  directory (the repository itself may be reached through a link);
- a folder that holds other services (`.spec.zip`, param files or service
  folders), which would no longer be found;
- a local template that reads `seller.*` (in a body, an included file or a
  schema default the param file does not override), which only the platform can
  fill in: replace it with a parameter first.

A system template is rendered by the platform, so it needs an API key. If a
[populator](#populators) writes the param file, leave this service out of it,
or its next run undoes the change or marks the service deprecated.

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
