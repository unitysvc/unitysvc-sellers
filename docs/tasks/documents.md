# Add documents

Documents are the pages, examples and tests that go with a service: a getting
started guide, code examples, a connectivity test, terms of service, a logo.
[What documents and tests are for](https://unitysvc.com/docs?audience=seller&topic=document-and-test)

## Add a document

`documents` on a provider, an offering or a listing is a table of documents keyed
by title. A document is a file in the repository (`file_path`) or a page
elsewhere (`external_url`):

```toml
[documents."Getting started"]
category = "getting_started"
mime_type = "markdown"
file_path = "getting-started.md"
is_public = true

[documents."API reference"]
category = "api_reference"
mime_type = "url"
external_url = "https://acme.example/docs/api"
```

`file_path` is relative to the folder of the file that holds it, so a file can be
shared between services ([share a file](repository.md#share-a-file-between-services)).
Every field and category: [documents](../reference/documents.md).

Two shortcuts write a document for you, each a path or a URL: `logo` (on a
provider or an offering) becomes the document "Company Logo", and
`terms_of_service` (on a provider) becomes "Terms of Service".

## What upload does with each file

Upload reads each `file_path` and sends the document in one of three ways:

| File | Sent as |
|---|---|
| a code example or connectivity test (category `code_example` or `connectivity_test`) ending in `.j2` | the template itself; the platform renders it each time it is shown or run |
| any other file ending in `.j2` | rendered on your machine at upload, and the result sent |
| any other file | the file as it is |

A Markdown file's links and images that point at local files are uploaded too,
and the links rewritten to the uploaded copies.

A template rendered at upload is filled in before any customer enrolls, so it
cannot use `params` or `enrollment`; `specs validate` reports one that does. A
code example or connectivity test can, and counts as reading a
parameter that a channel requires.

A template rendered at upload can read the spec files it belongs to, through
the variables `provider`, `offering` and `listing`, and `interface` for a
document inside a user access interface:

```jinja
# {{ offering.name }}

{{ offering.description }}
```

How code examples and connectivity tests are written, and the variables they
read: [test a service](testing.md).

## Use a preset

A preset is a ready-made document from the `unitysvc-data` package, which is
installed with `unitysvc-sellers`. Name it with `$doc_preset`, and it stands for
the whole document:

```toml
[documents."Connectivity test"]
"$doc_preset" = "api_connectivity"
```

Other keys beside `$doc_preset` replace the preset's own (`meta` is merged key
by key). A preset that declares parameters takes them in a table, with `name`
for the preset:

```toml
[documents."Connectivity test"]
"$doc_preset" = { name = "container_connectivity", probe_path = "/health" }
description = "Check that the app answers"
```

Find presets and what they take with the `usvc_data` command:

```bash
usvc_data list                          # every preset, its category and language
usvc_data info api_connectivity         # what it does and the parameters it reads
usvc_data doc-preset api_connectivity   # the document it stands for
```

`usvc seller specs show <name>` prints a service with its presets replaced.

When a spec names a preset the installed `unitysvc-data` does not have, the
`specs` commands fetch the latest `unitysvc-data` release from PyPI into a cache
(`~/.cache/unitysvc-sellers/presets`, or `UNITYSVC_SELLER_PRESET_CACHE_DIR`)
and use that copy, without changing what is installed. This needs network
access; a failed fetch is retried after a minute at the earliest.

## Who may write test scripts

Code examples and connectivity tests are programs the platform runs. Unless you
are a trusted or partner seller, every document of category `code_example` or
`connectivity_test` must come from a preset, and each preset parameter must be a
plain value (letters, digits and `_./:@%+,?=~-`), never code; upload refuses
anything else.

For every seller, the platform replaces a preset document's content with its own
copy of that preset, so editing the file a preset points to changes nothing.

No preset tests a service that serves customers through Me services alone
(T5 to T7), so publishing one of those needs a trusted or partner seller:
see [the T5 recipe](../recipes/me-services-app.md).

## Instance specs

A container channel runs a Compose file, written as a document of category
`instance_spec` or with the offering's `instance_spec` shortcut:
[instance specs](../reference/documents.md#instance-specs) and the
[hosted app recipe](../recipes/hosted-app.md).
