# Migrating to unitysvc-core 0.3.0

Moved from the old File Schemas page. A record of what changed in
`unitysvc-core` 0.3.0, for specs written before it; the current rules are in
the [reference](../reference/channels.md).

`unitysvc-core` 0.3.0 refuses the listing-level parameter fields and the retired channel keys. Update specs before moving to a unitysvc-sellers release that requires it.

**Parameters move from the listing to the channel that reads them:**

| Before (listing) | After (the reading channel) |
| --- | --- |
| `user_parameters_schema` | `upstream_access_config.<channel>.params.schema` |
| `user_parameters_ui_schema` | `upstream_access_config.<channel>.params.ui_schema` |
| `service_options.ops_testing_parameters` | `upstream_access_config.<channel>.params.testing_defaults` |

Before, `listing.json`:

```json
{
  "user_parameters_schema": {
    "type": "object",
    "properties": {
      "base_url": { "type": "string", "title": "Upstream URL" },
      "api_key_secret": { "type": "string", "default": "HTTP_RELAY_API_KEY" }
    },
    "required": ["base_url", "api_key_secret"]
  },
  "user_parameters_ui_schema": { "base_url": { "ui:placeholder": "https://api.example.com" } },
  "service_options": {
    "ops_testing_parameters": {
      "base_url": "https://mock.unitysvc.dev/http",
      "api_key_secret": "HTTP_RELAY_API_KEY"
    }
  }
}
```

and `offering.json`:

```json
"upstream_access_config": {
  "plus": {
    "access_method": "http",
    "base_url": "{{ params.base_url }}",
    "api_key": "${ customer_secrets.{{ params.api_key_secret }} }",
    "is_primary": true
  }
}
```

After, the listing has none of the three, and `offering.json` holds them on the `plus` channel:

```json
"upstream_access_config": {
  "plus": {
    "base_url": "{{ params.base_url }}",
    "api_key": "${ customer_secrets.{{ params.api_key_secret }} }",
    "sort_order": 0,
    "params": {
      "schema": {
        "type": "object",
        "properties": {
          "base_url": { "type": "string", "title": "Upstream URL" },
          "api_key_secret": { "type": "string", "default": "HTTP_RELAY_API_KEY" }
        },
        "required": ["base_url", "api_key_secret"]
      },
      "ui_schema": { "base_url": { "ui:placeholder": "https://api.example.com" } },
      "testing_defaults": {
        "base_url": "https://mock.unitysvc.dev/http",
        "api_key_secret": "HTTP_RELAY_API_KEY"
      }
    }
  }
}
```

When several channels read the same parameter, each declares it. A required parameter that relied on its schema `default` for testing now also needs a `testing_defaults` value. The old fields are refused with:

- listing `user_parameters_schema`: `Enrollment parameters are declared on the listing (user_parameters_schema); declare them in the params of the channel that reads them instead (unitysvc/unitysvc#2726).`
- listing `user_parameters_ui_schema`: refused as an unknown field.
- `service_options.ops_testing_parameters`: `service_options.ops_testing_parameters is not supported: enrollment parameters are declared per channel; move the values to upstream_access_config.<channel>.params.testing_defaults (unitysvc/unitysvc#2726)`.

**Other channel keys:**

| Before | After |
| --- | --- |
| `"rate_limits": [...]` on a channel | Remove it. Declare limits on the provider (`provider.json` `rate_limits`) and name them in the channel's `rate_limit_refs`. |
| `"ops_rate_limit_refs": [...]` | Remove it (unknown key). |
| `"access_method": "http", "storage_type": "s3"` | `"access_method": "s3"`; the bucket fields stay as they are. |
| `"is_primary": true` | `"sort_order": 0` (lowest first; give the other channels higher numbers). |
| `timeout_ms`, `transport`, `response_rules` | Remove them; no gateway reads them. |
| `"raw": {...}` | Move its keys onto the channel (or server) itself. |
| `grants` / `depends_on` | Rename to `customer_access_requests`. |
| `customer_secrets_required`, `customer_secrets_optional` | Remove them; the platform derives them at upload. |
| A channel name with a space or `@` (`"OpenAI API"`) | Rename to a valid [channel name](../reference/names.md#channel-names) (`managed`); update channel-keyed `list_price` keys to match. |

For example, an S3 channel:

```json
// Before
"s3_upstream": {
  "access_method": "http",
  "storage_type": "s3",
  "bucket": "demo",
  "region": "us-east-1",
  "access_key": "${ secrets.S3_ACCESS_KEY }",
  "secret_key": "${ secrets.S3_SECRET_KEY }"
}

// After
"s3_upstream": {
  "access_method": "s3",
  "bucket": "demo",
  "region": "us-east-1",
  "access_key": "${ secrets.S3_ACCESS_KEY }",
  "secret_key": "${ secrets.S3_SECRET_KEY }"
}
```

And an MCP channel:

```json
// Before
"unitysvc": { "access_method": "mcp", "base_url": "https://mcp.example.com/mcp", "auth_mode": "none", "timeout_ms": 30000, "transport": "streamable_http" }

// After
"unitysvc": { "access_method": "mcp", "base_url": "https://mcp.example.com/mcp", "auth_mode": "none" }
```

Listings also change: a user access interface must be a [canonical gateway address](../reference/interfaces.md#canonical-user-access-interfaces), so an interface that read `{{ enrollment.code }}`, `{{ params.X }}` or `{{ routing_vars.X }}` (other than the SMTP and S3 exceptions), or pointed at an external URL, must be removed or rewritten.
