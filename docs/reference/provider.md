# Provider {#schema-provider_v1}

`provider.toml` (or `.json`, schema `provider_v1`) describes who operates the
upstream: one per provider directory. Citations name the file and function in
unitysvc-core <!-- core-version -->0.3.29<!-- /core-version --> (core).

### ProviderV1

<!-- fields:ProviderV1 -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string | yes |  | Unique provider identifier (URL-friendly, e.g., 'fireworks', 'anthropic') |
| `display_name` | string |  |  | Human-readable provider name (e.g., 'Fireworks AI', 'Anthropic') |
| `contact_email` | email | yes |  | Primary contact email for the provider |
| `secondary_contact_email` | email |  |  | Secondary contact email |
| `homepage` | URL | yes |  | Provider's homepage URL |
| `description` | string |  |  | Brief description of the provider |
| `status` | one of `draft`, `ready`, `deprecated` |  | `draft` | Provider status: draft (skip publish), ready (for review), or deprecated (retired) |
| `documents` | object of [DocumentData](documents.md#documentdata) |  |  | Documents associated with the provider, keyed by title (e.g. logo) |
| `rate_limits` | list of [ProviderAccountRateLimit](#provideraccountratelimit) |  |  | Ceilings the provider grants the seller's account, shared by every service and customer routed through that credential. Not per service, and not per customer — the gateway derives a customer's share from these. |
| `time_created` | date-time | yes |  | When this file was created; required, though the platform does not read it |
| `services_populator` | [ServicesPopulator](#servicespopulator) |  |  | A command that generates this provider's service files, for the seller's own tooling; the platform does not read it |
| `logo` | string or URL |  |  | The provider's logo: a path relative to this file, which must exist, or a URL. The catalog shows it for a service whose offering has no logo |
| `terms_of_service` | string or URL |  |  | Either a path to a .md file or a URL to terms of service |
<!-- /fields -->

`name` follows [the provider-name rules](names.md#provider-names) (core
`models/provider_v1.py`, `validate_name_format`). A namespaced service name starts with it (see
[Names](names.md#namespaced-and-top-level-names)).

`documents` takes the same document objects as an offering's: see
[Documents](documents.md).

## Rate limits {#provider-account-rate-limit-refs}

`rate_limits` declares the limits of your account with the upstream. A channel
consumes them by naming them in its `rate_limit_refs` (see
[Channels](channels.md#httpchannel)); every channel of yours that names a
limit draws on the same bucket (core `models/provider_data.py`,
`ProviderAccountRateLimit`).

- A limit is your account's, shared by every service and customer routed
  through that credential. You do not state any one customer's allowance: the
  gateway derives a customer's share from your account's limit.
- With `rate_limits` omitted, the gateway enforces no provider limit
  (core `models/provider_data.py`, `ProviderData.rate_limits`).

`concurrent` counts requests in flight and takes no `window`; every other unit
is counted over a `window`, which is then required (core
`models/provider_data.py`, `_window_matches_unit`).

### ProviderAccountRateLimit

<!-- fields:ProviderAccountRateLimit -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string | yes |  | Seller-scoped rate-limit bucket name. Channels reference this name via rate_limit_refs; all matching refs for the same seller consume the same live gateway bucket. |
| `limit` | integer | yes |  | Maximum allowed — in flight for `concurrent`, per window otherwise |
| `unit` | one of `requests`, `tokens`, `input_tokens`, `output_tokens`, `bytes`, `concurrent` | yes |  | What is being limited (requests, tokens, concurrent, …) |
| `window` | one of `second`, `minute`, `hour`, `day`, `month` |  |  | Time window. Omitted for `concurrent`, which is a gauge rather than a counter. |
| `description` | string |  |  | Where the number came from, e.g. the provider's published limit for this tier |
<!-- /fields -->

## Populating services {#services-populator}

`services_populator` names a command that writes the provider's service files,
run by `usvc seller specs populate`. The command prefers a
`services_populator` in `templates/config.json` or a top-level `config.json`,
run from the repository root; one in a provider file is the older place, run
from that file's directory (sellers `src/unitysvc_sellers/populate.py`, `_populator_sources`).

### ServicesPopulator

<!-- fields:ServicesPopulator -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `command` | string or list of string |  |  | Command to execute for populating services (string or list of arguments) |
| `requirements` | list of string |  |  | Python packages to install before executing the command (e.g., ['any-llm-sdk[anthropic]']) |
| `envs` | object |  |  | Environment variables to set when executing the command (values converted to strings) |
<!-- /fields -->
