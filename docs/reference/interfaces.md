# Interfaces

A listing's `user_access_interfaces` are the addresses customers call: an
object keyed by interface name, each value an access interface. 
Citations name the file and function in unitysvc-core <!-- core-version -->0.3.28<!-- /core-version --> (core). A rule marked *checked at upload* is applied by the platform when you upload, not by `usvc seller specs validate`.

An interface is the service's address, the same for every caller. What a
request does once it arrives (which upstream, which credentials, which
enrollment) is the channel's job: see [Channels](channels.md).

### AccessInterfaceData

<!-- fields:AccessInterfaceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `access_method` | one of `http`, `websocket`, `grpc`, `smtp`, `mcp` |  | `http` | Type of access method |
| `base_url` | string | yes |  | Base URL for api access |
| `description` | string |  |  | Interface description |
| `routing_key` | object |  |  | Request routing key for matching (e.g., {'model': 'gpt-4'}) |
| `is_active` | boolean |  | `true` | Whether interface is active |
| `is_primary` | boolean |  | `false` | Whether this is the primary interface |
| `sort_order` | integer |  | `0` | Display order |
<!-- /fields -->

## Routing keys {#routing-keys}

Several services can share one gateway path, such as
`${API_GATEWAY_BASE_URL}/v1/chat`. The gateway then tells them apart by the
request's routing key, which it builds from the request body: for an API call,
its `model` field, as in `{"model": "gpt-4"}`.

- An interface with a `routing_key` answers a request whose key equals it
  exactly: the same keys and the same values.
- An interface without a `routing_key` answers any request on its path, but
  only when no interface on that path matches the request's key exactly.
- A request that carries no key matches every interface on the path. If those
  interfaces belong to more than one service, the request is refused as
  ambiguous, so give each service on a shared path its own `routing_key`.

## Canonical user access interfaces {#canonical-user-access-interfaces}

Core renders `{{ service_name }}` (the listing's `name`) and then requires
(`models/validators.py`, `validate_listing_interfaces_are_canonical`):

- **A gateway address.** The `base_url` is one of `${API_GATEWAY_BASE_URL}`,
  `${S3_GATEWAY_BASE_URL}`, `${SMTP_GATEWAY_BASE_URL}` or
  `${MCP_GATEWAY_BASE_URL}`, optionally followed by `/` and a path. No external
  URL, other variable or secret.
- **No template left over.** `{{ service_name }}` is the only template an
  interface may use: nothing else is rendered into a stored interface, so
  `{{ routing_vars.X }}` would stay literal.
- **Nothing per-enrollment.** An interface may not read `enrollment.*` or
  `params.*`. An enrollment is reached at `/e/<CODE>` on the API gateway, an
  address the platform provides for every enrollment; you do not declare it.

The one exception is `{{ enrollment.code }}` as the **whole** SMTP
`routing_key.username`, or the **whole** S3 bucket segment, where the protocol
has no `/e/` path:

```json
{
    "user_access_interfaces": {
        "smtp_enrollment": {
            "access_method": "smtp",
            "base_url": "${SMTP_GATEWAY_BASE_URL}",
            "routing_key": { "username": "{{ enrollment.code }}" }
        },
        "s3_enrollment": {
            "base_url": "${S3_GATEWAY_BASE_URL}/{{ enrollment.code }}"
        }
    }
}
```

An enrollment code is six characters of Crockford base32.

Every Jinja reference must also resolve: `routing_vars.X` against the
listing's `service_options.routing_vars`, `enrollment.X` against `code` and
`id`. A listing declares no parameters, so `params.X` never resolves (core
`models/validators.py`, `validate_listing_jinja_var_references`).

## Rules by gateway {#rules-by-gateway}

| Gateway | Rule | Code (core) |
|---|---|---|
| API | Path rules: see [Names](names.md#gateway-paths). | `models/validators.py`, `validate_listing_gateway_base_urls` |
| SMTP | `base_url` is exactly `${SMTP_GATEWAY_BASE_URL}`, and `routing_key.username` selects the service. | `models/validators.py`, `validate_listing_smtp_base_urls` |
| S3 | The bucket alias after `${S3_GATEWAY_BASE_URL}/` follows the S3 bucket-name rules, without the `xn--` prefix or the `-s3alias` / `--ol-s3` suffixes. | `models/validators.py`, `validate_s3_gateway_alias`, `validate_listing_s3_base_urls` |
| MCP | `base_url` is exactly `${MCP_GATEWAY_BASE_URL}`, `access_method` is `mcp`, and `routing_key.namespace` is at most 24 characters of `^[a-z0-9][a-z0-9_]*$`. | `models/validators.py`, `MCP_NAMESPACE_MAX_LEN`, `validate_listing_mcp_base_urls` |

An offering with an `mcp` channel, or with the capability `mcp-delegation`,
needs `service_type: "mcp"`, and an `mcp` service needs an `mcp` channel (core
`models/validators.py`, `validate_mcp_offering`).

## Interface names {#interface-names}

Keys match `^[a-z0-9][a-z0-9_-]*$` (core `models/validators.py`, `_INTERFACE_NAME_PATTERN`).

## When a listing has interfaces {#when-required}

- A service with an active channel that the gateway forwards to (one that is
  neither a container channel nor a `me_bound` channel without an endpoint)
  needs at least one interface (checked at upload).
- An external app (an offering with no channel) has no interface and no
  `list_price` (core `validator.py`, `validate_external_app_listing`).
