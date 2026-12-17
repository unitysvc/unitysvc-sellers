# Listing {#schema-listing_v1}

`listing.toml` (or `.json`, schema `listing_v1`) describes how the service is
sold: its name, its price to customers, the addresses customers call and the
documents they read. Citations name files in `unitysvc-core` 0.3.28 (core), or
the platform backend (backend) for rules only the upload checks.

### ListingV1

<!-- fields:ListingV1 -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string | yes |  | Service identifier (service_name). REQUIRED. Either a namespaced '&lt;provider&gt;/&lt;service-name&gt;[@variant]' or a bare top-level name. |
| `display_name` | string |  |  | Human-readable listing name (e.g., 'Premium GPT-4 Access', 'Enterprise AI Services') |
| `status` | one of `draft`, `ready`, `deprecated` |  | `draft` | Listing status: draft (skip publish), ready (ready for admin review), or deprecated (retired) |
| `list_price` | one of 19 types, see [pricing](pricing.md) |  |  | List price: Listed price for customers |
| `currency` | one of `USD`, `EUR`, `GBP`, `JPY`, `CNY`, `CAD`, `AUD`, `CHF`, `INR`, `KRW`, `BTC`, `ETH`, `USDT`, `USDC`, `TAO`, `CREDITS` |  | `USD` | Currency for list_price (indexed for filtering) |
| `user_access_interfaces` | object of [AccessInterfaceData](interfaces.md#accessinterfacedata) |  |  | User access interfaces for the listing, keyed by name |
| `documents` | object of [DocumentData](documents.md#documentdata) |  |  | Documents associated with the listing, keyed by title (e.g. service level agreements) |
| `audience` | list of string |  |  | Who the service is for and what a buyer must know before enrolling, as short plain-text phrases (e.g. 'US customers only / export restrictions may apply'). Shown before enrollment; informational only, never enforced. At most 8 phrases of 1-120 characters, no URLs or markup. |
| `service_options` | object |  |  | Service-specific options that modify backend behavior. Keys are option names, values are option configurations. The backend decides which options it supports. |
| `time_created` | date-time | yes |  |  |
<!-- /fields -->

The field tables of the parts live on their own pages:
[`list_price`](pricing.md), [`user_access_interfaces`](interfaces.md) and
[`documents`](documents.md).

## Rules {#rules}

- **`name`** is the service name: see [Names](names.md). A namespaced name
  starts with the provider's name (core `validator.py:1383`).
- **External apps.** When the offering declares no channel, the listing has no
  `user_access_interfaces` and no `list_price` (core `validator.py:851`).
- **Connectivity test.** The listing has a document of category
  `connectivity_test`, unless the offering declares no channel or only
  container channels (core `validator.py:869`). See
  [Documents](documents.md#connectivity-tests).
- **Parameters** are declared on channels; a listing's
  `user_parameters_schema` is refused (core `parameter_usage.py:225`).
- **`list_price`**: `base_cost` prices a container channel only (core
  `base_cost.py:74`). A channel-keyed price names only channels the offering
  declares (backend `app/crud/service.py:976`, `_validate_list_price_channels`).
- **Status.** The upload refuses a service whose provider, offering or listing
  is `draft`, and an omitted `status` is `draft` (backend
  `app/workers/ingest_tasks/service.py:870`).

## Audience {#audience}

`audience` lists short phrases saying who the service is for and what a buyer
must know before enrolling. At most 8 phrases, each 1 to 120 characters,
plain text (no URLs or markup, no line breaks), none twice (core
`models/listing_data.py:121`).

```json
"audience": [
  "Rice University students (enrollment at Rice required)",
  "US customers only"
]
```

## Service options {#service-options}

`service_options` takes only these keys (core `models/validators.py:373`,
`validate_service_options`):

| Key | Value |
|---|---|
| `default_visibility` | `public`, `unlisted` or `private`: the visibility the upload applies. |
| `enrollment` | An object of `limit`, `limit_per_customer`, `limit_per_user` (positive integers) and `required` (boolean: the service needs an enrollment even when nothing else makes it). |
| `routing_vars` | An object of values channels read as `{{ routing_vars.NAME }}`. |
| `prompt_recurrence` | Boolean: offer recurrence options at enrollment. |
| `recurrence_min_interval_seconds`, `recurrence_max_interval_seconds` | Integers of at least 1, the minimum not above the maximum. |
| `recurrence_allow_cron` | Boolean. |

`ops_testing_parameters` is retired: put the values in the channel's
`params.testing_defaults`.
