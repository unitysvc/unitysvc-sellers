# Set up a repository

A seller repository is a folder under version control. The `usvc seller specs`
commands read it; nothing in it reaches the platform until you upload.

## Layout

```text
my-services/
├── specs/
│   └── acme/                      # provider
│       ├── notes-app/             # one service folder
│       │   ├── provider.toml
│       │   ├── offering.toml
│       │   ├── listing.toml
│       │   └── service.json       # written by upload
│       └── chat.json              # a param file
├── templates/                     # local templates, for param files
├── promotions/                    # promotion files
├── groups/                        # service group files
└── expanded/                      # written by `specs expand`; never read back
```

Only `specs/` is needed to start. The other folders are described on the pages
that use them: [many services](many-services.md) (`templates/` and param files),
[promotions and groups](catalog-extras.md), and the recipe for
[joining a pooled service](../recipes/platform-member.md) (`member-services/`).
Folders whose names start with `.` are skipped.

## The service folder

Each service is one folder holding `provider`, `offering` and `listing` files.
The folder path under `specs/` is the service name, and must equal
`listing.name`: the folder `specs/acme/notes-app/` holds the listing named
`acme/notes-app`. Names may have more segments (`acme/llama/8b`); see
[names](../reference/names.md#the-service-name-is-listingname).

Each folder carries its own provider file, even when many folders share a
provider, so each one can be validated, tested and uploaded alone. The file name
says what a file is; a file must not have a `schema` field.

What goes in each file: [provider](../reference/provider.md),
[offering](../reference/offering.md), [listing](../reference/listing.md), and
the [element map](../choose/element-map.md) for which elements your service
needs.

## File formats

Each spec file is JSON or TOML, decided by its extension. Write exactly one
format for each file: a folder with both `offering.json` and `offering.toml`
fails validation. Different files of one folder may use different formats.

- JSON must be strict JSON: no comments, no trailing commas.
- TOML allows comments, which is why the recipes show TOML first.

`usvc seller specs format` rewrites JSON files in a canonical form (sorted keys,
two-space indent) and removes trailing whitespace and extra blank lines at the
end of JSON, TOML and Markdown files. It does not parse TOML, so a TOML syntax
error passes `format --check`; `specs validate` reports it.

`format` works on every JSON, TOML and Markdown file under the folder it is run
in, not only `specs/`. Run it from the repository root, or pass a folder:

```bash
usvc seller specs format specs
usvc seller specs format --check specs   # report, change nothing (for CI)
```

## Where commands look

Run the commands from the repository root.

- `specs validate [DIR]` takes the folder it is given, or the current folder,
  and validates `DIR/specs` if it exists, else `DIR/services/specs`, else `DIR`
  itself.
- The other `specs` commands, `specs upload` included, search the current folder
  and everything under it for service folders, so running them inside `specs/`
  works too. Each service is found by its listing file and named by
  `listing.name`.

```bash
usvc seller specs validate
usvc seller specs list services
usvc seller specs show acme/notes-app
```

`specs show` prints a service's three files as one JSON object, with
[presets](documents.md#use-a-preset) replaced by the documents they stand for.

## `service.json`

The first upload of a folder creates a service and writes its id to
`service.json` in that folder. Commit it. How upload uses it:
[service.json](publish.md#servicejson).

## Share a file between services

A `file_path` in a spec file is relative to the folder of the file that holds
it. One file can serve many services:

```text
specs/acme/
├── docs/description.md
├── llama-8b/listing.toml      # file_path = "../docs/description.md"
└── llama-70b/listing.toml     # file_path = "../docs/description.md"
```

A reference must be a relative path that stays inside the Git repository,
also after following symlinks. Outside a repository, the boundary is the folder
that holds `specs/`. An absolute path or a file outside the boundary is an
error, including a local image or link in a Markdown document.

How documents are written and sent: [documents](documents.md).

## Start from an example

Each [recipe](../choose/service-models.md) has a complete example that passes
`specs validate`. Copy its folder, then rename the provider and service.
