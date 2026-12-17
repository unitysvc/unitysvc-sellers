# Exports and access requests {#exports}

Two fields make one service usable by another. An offering's `exports` says
what other services may ask of it. A channel's `customer_access_requests` asks
the enrolling customer to let this service use other services, or platform
resources, on their behalf. The customer approves each request when they
enroll, and what they approve becomes the policy of the key the service uses
for them. All of it is defined in unitysvc-core <!-- core-version -->0.3.28<!-- /core-version --> `grants.py` (core),
whose module docstring describes the model. A rule marked *checked at upload*
is applied by the platform when you upload.

## Exports {#exports-field}

```json
"exports": {
  "permissions": {
    "read": ["GET /records/*"],
    "write": ["POST /records", "PUT /records/*"]
  },
  "options": {
    "type": "object",
    "properties": {
      "log_level": {"type": "string", "enum": ["debug", "info", "warn", "error"], "default": "info"}
    }
  },
  "options_ui_schema": {"log_level": {"ui:widget": "radio"}}
}
```

`exports` takes the keys `permissions`, `options` and `options_ui_schema`
(core `grants.py`, `parse_exports`).

### Permissions {#permissions}

- Without `permissions`, the service exports one permission, `invoke`, on
  every route (`* /*`). With `permissions`, it exports exactly those, and
  `invoke` only if declared.
- A permission name matches `^[a-z][a-z0-9_]*$`, and each route is
  `<METHOD> /<path>`, where the method is `*` or an HTTP method and the path
  may use `*` (core `grants.py`, `_ROUTE`, `_PERMISSION_NAME`).
- Permissions are never inferred from HTTP methods.

### Options {#options}

`options` is a JSON Schema object of what a grant may customize (core
`grants.py`, `_check_options_schema`):

- `"type": "object"`, and only declared properties are accepted.
- Every option is optional: no `required`.
- No `$ref`: the schema is self-contained.
- Each property is a `string`, `integer`, `number`, `boolean`, or `array` of
  strings, so a grant can store it in query-string syntax (`log_level=warn`,
  arrays comma-joined). Names match `^[a-z][a-z0-9_]*$`.
- A property's `default` applies when the policy does not set it.

The gateway never changes a service's upstream URL to carry options, and the
policy never reaches a seller. A service implemented in the gateway applies
its options itself. A proxied service applies one only where its channel maps
it into the upstream request, so until such a mapping exists, options are
enforced by gateway-implemented services only (core `grants.py`, module
docstring).

## Customer access requests {#customer-access-requests}

On any channel of `upstream_access_config`:

```json
"customer_access_requests": [
  {
    "object": "service:log",
    "permissions": ["invoke"],
    "required": true,
    "justification": "Records the result of each check you run",
    "options": "log_level=warn",
    "limits": {"count_per_day": 1000}
  }
]
```

A request takes these keys (core `grants.py`, `_REQUEST_KEYS`, `validate_access_requests`):

| Key | Required | Meaning |
|---|---|---|
| `object` | yes | `service:<name>`, `resource:room`, `resource:container`, or `apikey`. `service:*` is refused. |
| `permissions` | yes, except for `apikey` | What the service needs from the object. |
| `required` | yes | `true` if the service cannot work without it; `false` lets the customer decline. |
| `default` | no | Only on an optional request: `true` starts it approved in the enrollment form. |
| `justification` | yes | Why, in words the customer reads before approving. |
| `options` | no | Option values in query-string syntax. The customer cannot change them. |
| `limits` | no | Suggested limits that pre-fill the form (see [Limits](#limits)). |

A request grants nothing by itself. Several requests may name one object if
each fixes an option to a different value. A channel with requests is
[`me_bound`](channels.md#channel-type).

`specs validate` checks only the shape of each request. The upload also checks
each against the target's published `exports`: every permission must be one
the target exports, `invoke` included, and every option must be exported and
valid for it (checked at upload).

### Longer-lived keys {#apikey}

A key leased for the enrollment lives an hour. One `apikey` request asks for
longer: it takes only `object`, `required`, `justification` and
`limits.api_key_lifespan`, whole seconds from 1 to 86400, and grants nothing
(core `grants.py`, `APIKEY_OBJECT`, `_check_apikey_request`).

```json
{"object": "apikey", "required": false, "limits": {"api_key_lifespan": 14400},
 "justification": "Batch runs take up to four hours"}
```

### Rooms {#resource-only-apps-commons}

`resource:room` asks for a room the platform provisions for the enrollment. Its
`kind` option is one of `chat`, `support`, `announcement` and `discussion`, and
the kind bounds the permissions (core `grants.py`, `ROOM_KINDS`).
`max_members` and `max_retention` (seconds) cap the room: the room's owner
may then keep messages for at most `max_retention` seconds. Enrollments
provision only `chat` and `support` rooms, and a `support` room keeps all its
messages, so it takes no `max_retention` (both checked at upload). See
[`client.rooms`](../sdk-guide.md#clientrooms) for how a room reports its
retention.

A channel whose only content is such a request needs no upstream server, and
its service no user access interface; it then needs a connectivity test of its
own (see [Documents](documents.md#connectivity-tests)).

```json
"upstream_access_config": {
  "free": {
    "customer_access_requests": [{
      "object": "resource:room",
      "permissions": ["create"],
      "required": true,
      "justification": "Creates your group room during enrollment",
      "options": "kind=chat&max_members=100"
    }]
  }
}
```

## Limits {#limits}

Any service can be limited, since the platform meters every call (core
`grants.py`, `_LIMIT`, `validate_limits`):

| Key | Value |
|---|---|
| `count_per_hour`, `count_per_day`, `count_per_month`, `count_total` | a positive integer: calls |
| `amount_per_hour`, `amount_per_day`, `amount_per_month`, `amount_total` | a positive decimal: money spent |
