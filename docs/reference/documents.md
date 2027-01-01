# Documents

`documents` on a provider, an offering or a listing is an object of documents
keyed by title. A document is a file in the repository (`file_path`) or a page
elsewhere (`external_url`). Citations name the file and function in unitysvc-core <!-- core-version -->0.3.31<!-- /core-version -->
(core). How to write the documents themselves is in
[Add documents](../tasks/documents.md).

### DocumentData

<!-- fields:DocumentData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `description` | string |  |  | Document description |
| `mime_type` | one of `markdown`, `python`, `javascript`, `bash`, `html`, `json`, `text`, `pdf`, `jpeg`, `png`, `svg`, `webp`, `url` | yes |  | Document MIME type |
| `version` | string |  |  | Document version |
| `category` | one of `getting_started`, `api_reference`, `tutorial`, `code_example`, `code_example_output`, `connectivity_test`, `instance_spec`, `request_template`, `use_case`, `troubleshooting`, `changelog`, `best_practice`, `specification`, `service_level_agreement`, `terms_of_service`, `statement`, `invoice`, `logo`, `avatar`, `blog_content`, `blog_banner`, `attachment`, `other` | yes |  | Document category for organization and filtering |
| `meta` | object |  |  | Settings for the document, by category, e.g. an instance spec's format and sha256 |
| `file_path` | string |  |  | Path to file to upload (mutually exclusive with external_url) |
| `external_url` | string |  |  | URL of the document, used instead of file_path |
| `sort_order` | integer |  | `0` | Sort order within category |
| `is_active` | boolean |  | `true` | Whether document is active |
| `is_public` | boolean |  | `false` | Whether document is publicly accessible without authentication |
<!-- /fields -->

## Rules {#rules}

- **`file_path`** is a relative path to a file that exists, never a URL; use
  `external_url` for a URL (core `validator.py`, `_file_reference_errors`).
- **`meta.output_contains`** is refused. A test passes or fails on its exit
  code (core `models/documents.py`, `_no_output_contains`).

## Connectivity tests {#connectivity-tests}

A listing has at least one document of category `connectivity_test` (core
`validator.py`, `validate_connectivity_test_exists`). An external app and a container-only service need none.
One of them must be active (checked at upload).

A test's `meta.channels` names the channels it runs for; a test without it runs
for all of them. When the listing has no user access interface, each
`me_bound` channel without an endpoint, and each container channel, needs an
active test, not skipped, that runs for it (checked at upload).

## Instance specs {#instance-specs}

A document of category `instance_spec` is the Compose file a container
channel runs (core `models/documents.py`, `_instance_spec_format`):

- `meta.format` is a supported format (`compose`, the default).
- It has exactly one of `file_path` and `external_url`.
- `external_url` and `meta.source` pass the snapshot-URL check; `meta.sha256`
  is a SHA-256.
- `meta.environment` is refused: set values in the container channel's
  `environment`.

The offering's `instance_spec` field is the shortcut for one such document.

An `https` URL is a snapshot source: upload sends the URL, and the platform
fetches it once at upload and runs that copy, so upload again to refresh it.
For `specs validate` and the local test the SDK downloads it into memory: https
only, at most 1 MiB, within 15 seconds, at most 3 redirects, public addresses
only, with a `github.com/<owner>/<repo>/blob/<ref>/<path>` page read from
`raw.githubusercontent.com`. With `meta.sha256`, a file with other content is
refused.
