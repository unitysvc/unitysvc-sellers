# Offering {#schema-offering_v1}

`offering.toml` (or `.json`, schema `offering_v1`) describes what the service
is and how the platform reaches it: its channels, what the platform pays you,
what it exports to other services. 
Citations name the file and function in unitysvc-core <!-- core-version -->0.3.31<!-- /core-version --> (core). A rule marked *checked at upload* is applied by the platform when you upload, not by `usvc seller specs validate`.

### OfferingV1

<!-- fields:OfferingV1 -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string | yes |  | Technical service name (e.g., 'gpt-4') |
| `display_name` | string |  |  | Human-readable service name for display (e.g., 'GPT-4 Turbo', 'Claude 3 Opus') |
| `service_type` | one of `llm`, `embedding`, `image_generation`, `notification`, `email`, `content`, `streaming`, `compute`, `container`, `proxy`, `gateway`, `mcp`, `database`, `monitoring`, `analytics`, `communication`, `buy_and_sell` |  |  | Category for grouping/comparison; omit it when none fits, and describe the service with capabilities and tags |
| `capabilities` | list of string |  | `[]` | Specific features this service provides (e.g., 'text_to_speech', 'embedding') |
| `summary` | string | yes |  | One-line marketplace summary (max 200 characters) — shown on collapsed catalog rows and cards. Required everywhere, deliberately: the teaser is part of the offering, not an optional garnish. Renames the vestigial ``tagline`` field. |
| `description` | string | yes |  | Service description (long-form; the summary carries the teaser) |
| `status` | one of `draft`, `ready`, `deprecated` |  | `draft` | Offering status: draft (skip publish), ready (for review), or deprecated (retired) |
| `details` | object |  | `{}` | Dictionary of static features and information. Its 'links' key holds the product links (label -&gt; https:// URL, including 'homepage'), required when the offering declares no channel |
| `payout_price` | one of 19 types, see [pricing](pricing.md) |  |  | Payout pricing: How to calculate seller payout |
| `upstream_access_config` | object of one of 5 types, see [channels](channels.md) |  | `{}` | Upstream access channels, keyed by channel name; omit for an external app |
| `exports` | object |  |  | How other services may use this one (what a customer access request can ask for): {"permissions": {&lt;name&gt;: ["&lt;METHOD&gt; /&lt;path&gt;", ...]}, "options": &lt;JSON Schema object of the options a grant may set&gt;, "options_ui_schema": &lt;rjsf uiSchema&gt;}. Without permissions, the service exports one, invoke, on every route; with permissions, exactly those (invoke only if declared), so a data service declaring read/write is never reached by invoke or service:\*. Omitted: invoke only, no options. |
| `documents` | object of [DocumentData](documents.md#documentdata) |  |  | Documents associated with the service, keyed by title (e.g. tech spec.) |
| `currency` | one of `USD`, `EUR`, `GBP`, `JPY`, `CNY`, `CAD`, `AUD`, `CHF`, `INR`, `KRW`, `BTC`, `ETH`, `USDT`, `USDC`, `TAO`, `CREDITS` |  | `USD` | Currency for payout_price |
| `tags` | list of string |  |  | List of tags for the service (arbitrary strings) |
| `time_created` | date-time | yes |  | When this file was created; required, though the platform does not read it |
| `logo` | string or URL |  |  | The service's logo: a path relative to this file, which must exist, or a URL. Without one the catalog shows the provider's logo |
| `instance_spec` | string or URL |  |  | The Compose file a container service runs: a path relative to this file, or an https URL (a snapshot source, fetched once at upload). Shortcut for one instance_spec Document |
<!-- /fields -->

The field tables of the parts live on their own pages:
[`upstream_access_config`](channels.md), [`payout_price`](pricing.md),
[`exports`](exports.md) and [`documents`](documents.md).

## Rules {#rules}

- **`name`** follows the service-name grammar, so it may have `/`-separated
  segments, as in `Qwen/Qwen2.5-Coder-7B-Instruct`: see
  [Names](names.md#grammar) (core `models/offering_v1.py`,
  `validate_name_format`, which calls `validate_service_identifier`). It is the
  upstream's own name, not the service name.
- **LLM offerings.** When `service_type` is `llm`, `details.context_length`
  and `details.parameter_count` are both present, each a positive integer or
  `null` for unknown (core `validator.py`, `validate_llm_offering_metadata`).
- **`details.model`**, when present, matches `^[a-z0-9][a-z0-9._:-]*$`: lower
  case, no `org/` prefix (core `validator.py`, `validate_offering_model_name`).
- **Instance spec.** An offering with a container channel has exactly one
  instance spec, the `instance_spec` field or one document of category
  `instance_spec`; any other offering has none (core
  `models/offering_v1.py`, `_one_instance_spec`).
- **MCP.** An `mcp` channel or the capability `mcp-delegation` needs
  `service_type: "mcp"`, and an `mcp` service needs an `mcp` channel (core
  `models/validators.py`, `validate_mcp_offering`).
- **`payout_price`** may not contain `base_cost`, which is a list price only
  (core `base_cost.py`, `validate_base_cost_payout_price`).

## Product links {#product-links}

`details.links` maps display labels to the product's own pages. When present
it holds at most 10 links, labels of at most 40 characters, `https://` URLs
without credentials, and a `homepage` (core `models/validators.py`, `validate_details_links`).

```json
"details": {
  "links": {
    "homepage": "https://app.example",
    "documentation": "https://app.example/docs"
  }
}
```

`usvc seller specs run-tests` checks that each link answers, as its last step;
`--skip-links` skips that.

## External apps {#external-apps}

An offering with no channel (`upstream_access_config` omitted or `{}`) is an
external app, used at its own site:

- `details.links.homepage` is required (core `models/validators.py`, `validate_details_links`).
- Its listing has no `user_access_interfaces` and no `list_price` (core
  `validator.py`, `validate_external_app_listing`).
- It needs no connectivity test (core `validator.py`, `validate_connectivity_test_exists`).

There is no `external` channel type: see [Channels](channels.md#channel-type).

## Capabilities {#capabilities}

Each entry of `capabilities` is either an official id or your own declaration
written `name | explanation`. These rules are checked at upload:

- A bare entry must be an official id, exactly. Any other bare string is
  refused.
- In `name | explanation`, the text splits at the first `|`. The name is at
  most 64 characters, the explanation at most 500, neither with control
  characters.
- An offering has at most 32 capabilities.

The official ids:

| Kind | Ids |
|---|---|
| Passthrough | `http-relay`, `sink`, `notification-relay`, `smtp-relay`, `mcp-delegation`, `s3-read-proxied`, `s3-read-redirect`, `smtp-to-http`, `http-to-smtp` |
| Messaging and monitoring | `deliver-message`, `receive-message`, `probe-target`, `deliver-to-mailbox` |
| Model inference | `chat`, `image-text-to-text`, `embed`, `speech-to-text`, `rerank`, `image-generate`, `image-edit`, `video-generate`, `text-to-speech`, `moderate` |

Each official id has a topic on unitysvc.com
(`https://unitysvc.com/topics/capability-<id>`) with its input and output. A
chat model that also accepts images declares both `chat` and
`image-text-to-text`. Attributes that only qualify a capability, such as tool
use or context size, go in `details`.

```json
"capabilities": [
  "chat",
  "invoice-extract | Reads an invoice PDF you upload and returns the vendor, date, line items and totals as JSON."
]
```
