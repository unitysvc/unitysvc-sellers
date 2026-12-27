# Channels {#upstream-access-config}

An offering's `upstream_access_config` is an object of channels keyed by
channel name. A channel is one way the service is delivered: which upstream the
gateway forwards to, with which credentials, and what the enrolling customer
supplies or approves. Each channel can be priced on its own (see
[Pricing](pricing.md#channelpricedata)). An external app, used at its own site,
declares no channel: omit `upstream_access_config` or leave it `{}`.

Citations name the file and function in unitysvc-core <!-- core-version -->0.3.29<!-- /core-version --> (core) that
`usvc seller specs validate` runs. A rule marked *checked at upload* is applied
by the platform when you upload, not by `specs validate`.

## Choosing the channel model {#access-method}

`access_method` selects the channel's model and its server model (core
`models/channel.py`, `_access_method`):

| `access_method` | Channel | Server |
|---|---|---|
| `http` (the default) | [HttpChannel](#httpchannel) | [HttpServer](#httpserver) |
| `smtp` | [SmtpChannel](#smtpchannel) | [SmtpServer](#smtpserver) |
| `s3` | [S3Channel](#s3channel) | [S3Server](#s3server) |
| `mcp` | [McpChannel](#mcpchannel) | [McpServer](#mcpserver) |
| `container` | [ContainerChannel](#containerchannel) | [HttpServer](#httpserver) |

Channel names follow [the channel-name rules](names.md#channel-names).

## Channel type {#channel-type}

`type` is one of `unbound`, `secret_bound`, `enrollable` and `me_bound`, and is
normally derived: leave it out and the platform works it out from the channel
at upload (core `models/channel.py`, `ChannelType`). A seller may declare `enrollable`
to state it (core `models/channel.py`, `_ChannelBase.type`). A declared type must equal the
derived one (checked at upload).

The platform derives it in this order (at upload):

1. A `container` channel is `enrollable`.
2. A channel with a non-empty `customer_access_requests` is `me_bound`.
3. A channel that reads `{{ params.* }}` or `{{ enrollment.* }}` anywhere is
   `enrollable`.
4. A channel that reads a `${ customer_secrets.X }` the customer must supply
   (no default, or an empty one) is `secret_bound`. Platform-reserved (`__`)
   and hidden (`_`) names do not count.
5. Anything else is `unbound`.

There is no `external` type. An app used at its own site declares no channel,
and `"type": "external"` is refused (checked at upload).

## Servers {#servers}

A channel's connection fields live in `servers`, one entry per endpoint. With
one endpoint, write its fields on the channel itself: they are read as
`servers[0]`. When the channel also has a `servers` list, each server takes
every channel field it does not set (core `models/channel.py`,
`_lift_connection_fields`). A `servers` list must not be empty, server names
must be unique, and every server must declare the same fields (checked at
upload).

A connection field that takes a number or a boolean (`port`, `tls`,
`read_timeout_ms`, `max_message_bytes`, `tls_verify`, `smtp_port`,
`smtp_tls`) also takes a string, so it can be a template such as
`{{ params.port }}` (core `models/channel.py`, `HttpServer`, `SmtpServer`).

## Credentials {#credentials}

`api_key`, on a channel or a server, is one of (core `validator.py`,
`validate_api_key_secrets`):

| Value | Meaning |
|---|---|
| `${ secrets.NAME }` | A secret of yours. |
| `${ customer_secrets.NAME }` | A secret of the customer's. |
| `{{ params.NAME }}` | An enrollment parameter whose schema marks it `"writeOnly": true` (see [secret parameters](parameters.md#secret-parameters)). |
| `${ customer_secrets.{{ params.NAME }} }` | The older per-enrollment form: the customer enters the *name* of one of their secrets as parameter `NAME`. Still accepted. |
| a value containing `{% ... %}` | A Jinja conditional, rendered at enrollment; this rule does not check it further. |
| `""` or `__strip__` | Remove the caller's platform key and send none. |
| `__forward__` | Forward the caller's platform key. Only when `base_url` has a fixed host that is `svcpass.com` or `unitysvc.com`, or ends in `.svcpass.com` or `.unitysvc.com` (core `validator.py`, `TRUSTED_FORWARD_HOST_SUFFIXES`, `validate_forward_disposition`). |
| `__sigv4__` | Sign the request with AWS SigV4. The channel needs `access_key`, `secret_key` and `sigv4_service` (core `validator.py`, `SIGV4_REQUIRED_FIELDS`, `validate_sigv4_disposition`). |

Spaces inside `${ ... }` are optional.

The same check covers `params.testing_defaults.api_key`, which must be a
`${ secrets.X }` or `${ customer_secrets.X }` reference or a `{% ... %}`
template: a disposition or `{{ params.NAME }}` is refused there. Use
`${ customer_secrets.X }`: the gateway refuses a parameter value that names
one of your secrets, the test enrollment's included, although validation and
upload accept it ([secret parameters](parameters.md#secret-parameters)).

`specs validate` checks the `__forward__` host on a channel-level `api_key`,
against the channel's own `base_url`; a templated host is refused there.

Every `${ secrets.X }` and `${ customer_secrets.X }` reference in a channel
must be `NAME` or `NAME ?? default`, after the channel's templates are rendered
with its testing defaults (core `validator.py`, `_secret_reference_errors`).
A field whose whole value is a required `${ secrets.X }` needs `X` among your
secrets, and one that is a required `${ customer_secrets.X }` needs a secret of
yours named `X`, which stands in for the customer in the platform's tests
(checked at upload). A reference with `?? default` is not checked.

Never let a customer secret set the `base_url` (or host) of a channel that sends
your own key, as in `${ customer_secrets.X ?? https://api.example.com }` beside
`api_key = "${ secrets.KEY }"`: any customer could point it at their own server
and receive your key. Nothing in validation or upload refuses it.

## Request rules {#request-rules}

An HTTP channel's `request_rules` answer requests at the gateway, in order,
before dispatch (core `models/channel.py`, `RequestRule`):

- At most 32 rules, with unique names (`models/channel.py`, `_unique_rule_names`).
- `when` is not empty and at most 1024 bytes; leave it out to answer every
  request (`models/channel.py`, `_check_condition`).
- A response body is at most 8192 bytes; a string body needs `content_type`;
  at most 16 headers, none the gateway manages (`models/channel.py`, `_check_response`).

## Container channels {#container-channels}

A container channel runs the offering's instance spec on the platform (core
`models/channel.py`, `ContainerChannel`):

- Its `type` is `enrollable`, or left out (`models/channel.py`, `_check_container`).
- The offering has exactly one instance spec: the `instance_spec` field or one
  document of category `instance_spec` (core `models/offering_v1.py`, `_one_instance_spec`).
- `environment` values may contain only two templates: `{{ params.NAME }}` and
  `{{ enrollment.apikey }}` (`models/channel.py`, `_check_environment`).
- `entries` names must be unique, and each entry's service must have a size in
  `resources` (`models/channel.py`, `_check_container`).
- A `persist` volume takes `uid` and `gid` together, or neither
  (`models/channel.py`, `_check_owner`).
- It cannot be combined with other channels in one offering, and its
  `list_price` must cover the platform's cost of its size (both checked at
  upload).

## Persistent storage {#persistent-storage}

A volume the Compose file mounts is scratch space: writable, and lost when the
instance is replaced. To keep its files, persist it in the channel's `volumes`,
not in the file, so one file can back a channel that persists a volume and one
that does not. The file only mounts a named volume and declares it at the top
level:

```yaml
services:
  app:
    image: example/app:1.4
    volumes:
      - data:/var/lib/app
volumes:
  data:
```

```toml
[upstream_access_config.default.volumes.data]
type = "persist"
source = "{{ storage.path }}/data"
mode = "rw"
exclude = ["*-wal", "*-shm"]

[[upstream_access_config.default.customer_access_requests]]
object = "service:storage"
permissions = ["read", "write"]
required = true
justification = "Keeps the app's data between runs."
```

The fields are in [PersistVolume](#persistvolume). `specs validate` checks
(core `instance_spec.py`, `_volumes_overlay`, `_persist_requested`, and
`models/manifest.py`, `parse_persist_source`, `check_exclude`):

- Each key of `volumes` is a top-level volume of the file, and a persisted one
  is mounted by a service, at one path. `x-unitysvc-persist` in the file is
  refused.
- `source` is `{{ storage.path }}/<folder>`, a folder of the enrollment's own
  storage, or `{{ home.path }}/<folder>`, a folder of the customer's home.
  Only named volumes can be persisted; a bind mount or host path is refused.
  Two persisted volumes may not use the same folder of one store, or one inside
  the other.
- `exclude` holds at most 32 relative globs (`*`, `?`, `[...]`, and `**` across
  folders). `uid` and `gid` are given together or not at all.
- The channel asks the customer for the store in a required
  `customer_access_requests` entry: `service:storage`, or `service:home` with a
  `path` option that covers the folder. It needs `read`, and `write` too unless
  `mode` is `ro`.

The files are restored before the service starts and copied back while it runs
and when it stops. Nothing is deleted from storage; empty files, symbolic links
and files over 1 GiB are not stored; a crash can lose the last 30 seconds of
writes (as `specs validate` reports for each persisted volume). Files under
`{{ storage.path }}` belong to the enrollment, so a new enrollment starts
without them; a folder of the home outlives it. Because nothing
is deleted, exclude the write-ahead files of a SQLite database, as above. A
folder of the customer's home is shared by all their enrollments of the
service, so allow one enrollment per customer
([`service_options.enrollment`](listing.md#service-options)).

The local Docker test does not restore or copy back persisted volumes.

## Retired keys {#retired-keys}

These keys are refused with what to do instead (core `models/channel.py`, `RETIRED_CHANNEL_KEYS`):
`raw`, `is_primary`, `user_parameters_schema`, `user_parameters_ui_schema`,
`ops_testing_parameters`, `grants` (now `customer_access_requests`),
`rate_limits` (name the provider's limits in `rate_limit_refs`),
`storage_type`, `response_rules`, `timeout_ms`, `transport`,
`customer_secrets_required` and `customer_secrets_optional`.

## HTTP

### HttpChannel

<!-- fields:HttpChannel -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `type` | one of `unbound`, `secret_bound`, `enrollable`, `me_bound` |  |  | Normally derived by the platform; declare 'enrollable' to state it |
| `description` | string |  |  | Text shown to customers about this channel where the service says how to use it |
| `is_active` | boolean |  | `true` | false turns the channel off without deleting it: it is no longer routed, shown or enrollable |
| `sort_order` | integer |  |  | Channel rank, lowest first |
| `request_formats` | list of string |  |  | Request formats the channel serves |
| `rate_limit_refs` | list of string |  |  | Names of the provider's rate limits this channel consumes |
| `applicable_interfaces` | list of string |  |  | The user access interfaces that reach this channel (display only) |
| `customer_access_requests` | list of object |  |  | What the enrolling customer is asked to approve |
| `params` | [ChannelParams](parameters.md#channelparams) |  |  | The enrollment parameters the channel asks the customer for, read as {{ params.NAME }} |
| `access_method` | `http` |  | `http` | http, the default: an HTTP upstream |
| `servers` | list of [HttpServer](#httpserver) |  | `[]` | The servers the channel reaches. A server field written on the channel itself applies to every server that does not set it, or is the one server when servers is not given |
| `request_rules` | list of [RequestRule](#requestrule) |  |  | Rules the gateway checks in order before dispatch; the first that holds answers the request |
<!-- /fields -->

### HttpServer

<!-- fields:HttpServer -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  |  | Server name, unique within the channel |
| `weight` | integer |  |  | Relative share of traffic among the channel's servers |
| `acceptable_formats` | list of string |  |  | Request formats this server accepts |
| `base_url` | string | yes |  | Upstream base URL |
| `api_key` | string |  |  | A secret reference, a writeOnly enrollment parameter as {{ params.NAME }}, or one of '', '__strip__', '__forward__', '__sigv4__' |
| `routing_key` | object |  |  | Values the gateway routes on, e.g. model |
| `upstream_format` | string |  |  | The request format the upstream speaks |
| `read_timeout_ms` | integer or string |  |  | How long the gateway waits on this server for response bytes, in ms (gateway default 300000) |
| `request_transformer` | [RequestTransformer](#requesttransformer) |  |  | How the gateway rewrites a request before sending it to this server |
| `access_key` | string |  |  | AWS access key ID for SigV4 signing; required when api_key is '__sigv4__' |
| `secret_key` | string |  |  | AWS secret access key for SigV4 signing; required when api_key is '__sigv4__' |
| `session_token` | string |  |  | AWS session token for SigV4 signing; optional |
| `region` | string |  |  | AWS region for SigV4 signing (default us-east-1) |
| `sigv4_service` | string |  |  | AWS service name to sign for, e.g. bedrock; required when api_key is '__sigv4__' |
| `method` | string |  |  | HTTP method for requests to this server |
| `payload_format` | string |  |  | Body format sent upstream, e.g. msg |
| `auth_mode` | string |  |  | forward, static, customer_token or none |
| `auth_token` | string |  |  | Token used with auth_mode to authenticate |
| `headers` | object of string |  |  | Extra HTTP headers for this server |
| `max_message_bytes` | integer or string |  |  | Largest message size, in bytes |
| `tls_verify` | boolean or string |  |  | Whether to verify this server's TLS certificate |
| `smtp_target` | string |  |  | notify://smtp with auth_mode forward: the route on the platform's SMTP gateway to deliver through; required in that mode |
| `smtp_host` | string |  |  | notify://smtp with auth_mode static: the SMTP server to deliver to; required in that mode, and it may not be the platform's own SMTP gateway |
| `smtp_port` | integer or string |  |  | Port of smtp_host (default 587) |
| `smtp_tls` | boolean or string |  |  | TLS mode for smtp_host: starttls (the default), ssl or none |
| `smtp_username` | string |  |  | Login name for smtp_host; without it the message is sent without logging in |
| `smtp_password` | string |  |  | Login password for smtp_host |
| `mail_from` | string |  |  | notify://smtp: the sender when the message names none |
| `mail_to` | string |  |  | notify://smtp: the recipient when the message names none |
<!-- /fields -->

### RequestTransformer

<!-- fields:RequestTransformer -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `llm_translator` | string or object |  |  | Translate between LLM request dialects (a preset name or its config) |
| `msg_transformer` | object |  |  | Map the standard msg envelope |
| `proxy_rewrite` | object |  |  | Rewrite the upstream path and headers |
| `body_transformer` | object |  |  | Rewrite the request body |
| `set_body` | string |  |  | Replace the request body with this template |
<!-- /fields -->

### RequestRule

<!-- fields:RequestRule -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  |  | Shown in logs and the X-UnitySVC-Rule response header |
| `when` | string |  |  | A Lua expression evaluated by the gateway, e.g. header["x-github-event"] == "ping"; absent means every request |
| `respond` | [RuleResponse](#ruleresponse) | yes |  | The response the gateway answers with when the rule holds |
<!-- /fields -->

### RuleResponse

<!-- fields:RuleResponse -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `status` | integer | yes |  | HTTP status, 200-599 |
| `body` | object or list of any or string |  |  | An object or array is sent as JSON; a string is sent as is, with content_type |
| `content_type` | string |  |  | Content type of a string body, e.g. text/plain |
| `headers` | object of string |  |  | Extra response headers |
<!-- /fields -->

## SMTP

### SmtpChannel

<!-- fields:SmtpChannel -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `type` | one of `unbound`, `secret_bound`, `enrollable`, `me_bound` |  |  | Normally derived by the platform; declare 'enrollable' to state it |
| `description` | string |  |  | Text shown to customers about this channel where the service says how to use it |
| `is_active` | boolean |  | `true` | false turns the channel off without deleting it: it is no longer routed, shown or enrollable |
| `sort_order` | integer |  |  | Channel rank, lowest first |
| `request_formats` | list of string |  |  | Request formats the channel serves |
| `rate_limit_refs` | list of string |  |  | Names of the provider's rate limits this channel consumes |
| `applicable_interfaces` | list of string |  |  | The user access interfaces that reach this channel (display only) |
| `customer_access_requests` | list of object |  |  | What the enrolling customer is asked to approve |
| `params` | [ChannelParams](parameters.md#channelparams) |  |  | The enrollment parameters the channel asks the customer for, read as {{ params.NAME }} |
| `access_method` | `smtp` | yes |  | smtp: an SMTP relay |
| `servers` | list of [SmtpServer](#smtpserver) |  | `[]` | The servers the channel reaches. A server field written on the channel itself applies to every server that does not set it, or is the one server when servers is not given |
<!-- /fields -->

### SmtpServer

<!-- fields:SmtpServer -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  |  | Server name, unique within the channel |
| `weight` | integer |  |  | Relative share of traffic among the channel's servers |
| `acceptable_formats` | list of string |  |  | Request formats this server accepts |
| `host` | string | yes |  | Host name of the SMTP relay |
| `port` | integer or string |  |  | Port of the relay |
| `username` | string |  |  | Login name at the relay |
| `password` | string |  |  | Login password at the relay |
| `tls` | boolean or string |  |  | TLS setting for the connection to the relay |
| `to` | string |  |  | Recipient that replaces the message's own |
<!-- /fields -->

## S3

### S3Channel

<!-- fields:S3Channel -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `type` | one of `unbound`, `secret_bound`, `enrollable`, `me_bound` |  |  | Normally derived by the platform; declare 'enrollable' to state it |
| `description` | string |  |  | Text shown to customers about this channel where the service says how to use it |
| `is_active` | boolean |  | `true` | false turns the channel off without deleting it: it is no longer routed, shown or enrollable |
| `sort_order` | integer |  |  | Channel rank, lowest first |
| `request_formats` | list of string |  |  | Request formats the channel serves |
| `rate_limit_refs` | list of string |  |  | Names of the provider's rate limits this channel consumes |
| `applicable_interfaces` | list of string |  |  | The user access interfaces that reach this channel (display only) |
| `customer_access_requests` | list of object |  |  | What the enrolling customer is asked to approve |
| `params` | [ChannelParams](parameters.md#channelparams) |  |  | The enrollment parameters the channel asks the customer for, read as {{ params.NAME }} |
| `access_method` | `s3` | yes |  | s3: an S3-compatible bucket |
| `servers` | list of [S3Server](#s3server) |  | `[]` | The servers the channel reaches. A server field written on the channel itself applies to every server that does not set it, or is the one server when servers is not given |
<!-- /fields -->

### S3Server

<!-- fields:S3Server -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  |  | Server name, unique within the channel |
| `weight` | integer |  |  | Relative share of traffic among the channel's servers |
| `acceptable_formats` | list of string |  |  | Request formats this server accepts |
| `bucket` | string | yes |  | Name of the upstream bucket |
| `region` | string |  |  | Region of the bucket |
| `s3_endpoint` | string |  |  | Endpoint URL of the S3-compatible store that holds the bucket |
| `access_key` | string |  |  | Access key ID for the bucket |
| `secret_key` | string |  |  | Secret access key for the bucket |
| `session_token` | string |  |  | Session token for the bucket; optional |
| `base_path` | string |  |  | Key prefix inside the bucket |
| `addressing_style` | one of `path`, `virtual` |  |  | S3 addressing style for the bucket: path or virtual |
| `proxy_mode` | one of `proxy`, `redirect` |  |  | How the gateway serves objects: proxy or redirect |
<!-- /fields -->

## MCP

### McpChannel

<!-- fields:McpChannel -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `type` | one of `unbound`, `secret_bound`, `enrollable`, `me_bound` |  |  | Normally derived by the platform; declare 'enrollable' to state it |
| `description` | string |  |  | Text shown to customers about this channel where the service says how to use it |
| `is_active` | boolean |  | `true` | false turns the channel off without deleting it: it is no longer routed, shown or enrollable |
| `sort_order` | integer |  |  | Channel rank, lowest first |
| `request_formats` | list of string |  |  | Request formats the channel serves |
| `rate_limit_refs` | list of string |  |  | Names of the provider's rate limits this channel consumes |
| `applicable_interfaces` | list of string |  |  | The user access interfaces that reach this channel (display only) |
| `customer_access_requests` | list of object |  |  | What the enrolling customer is asked to approve |
| `params` | [ChannelParams](parameters.md#channelparams) |  |  | The enrollment parameters the channel asks the customer for, read as {{ params.NAME }} |
| `access_method` | `mcp` | yes |  | mcp: a remote MCP server |
| `servers` | list of [McpServer](#mcpserver) |  | `[]` | The servers the channel reaches. A server field written on the channel itself applies to every server that does not set it, or is the one server when servers is not given |
<!-- /fields -->

### McpServer

<!-- fields:McpServer -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  |  | Server name, unique within the channel |
| `weight` | integer |  |  | Relative share of traffic among the channel's servers |
| `acceptable_formats` | list of string |  |  | Request formats this server accepts |
| `base_url` | string | yes |  | URL of the upstream MCP server |
| `auth_mode` | string |  |  | none, seller_token or customer_token |
| `api_key` | string |  |  | The upstream credential; must be a secret reference, never a literal key |
| `credential` | string |  |  | 'caller_api_key' forwards the caller's own UnitySVC key upstream; first-party services only |
| `headers` | object of string |  |  | Extra HTTP headers for this server |
| `allowed_hosts` | list of string |  |  | Host names allowed for this server |
<!-- /fields -->

## Container

### ContainerChannel

<!-- fields:ContainerChannel -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `type` | one of `unbound`, `secret_bound`, `enrollable`, `me_bound` |  |  | Normally derived by the platform; declare 'enrollable' to state it |
| `description` | string |  |  | Text shown to customers about this channel where the service says how to use it |
| `is_active` | boolean |  | `true` | false turns the channel off without deleting it: it is no longer routed, shown or enrollable |
| `sort_order` | integer |  |  | Channel rank, lowest first |
| `request_formats` | list of string |  |  | Request formats the channel serves |
| `rate_limit_refs` | list of string |  |  | Names of the provider's rate limits this channel consumes |
| `applicable_interfaces` | list of string |  |  | The user access interfaces that reach this channel (display only) |
| `customer_access_requests` | list of object |  |  | What the enrolling customer is asked to approve |
| `params` | [ChannelParams](parameters.md#channelparams) |  |  | The enrollment parameters the channel asks the customer for, read as {{ params.NAME }} |
| `access_method` | `container` | yes |  | container: the channel runs the offering's instance spec; always enrollable |
| `servers` | list of [HttpServer](#httpserver) |  | `[]` | Optional HTTP servers the gateway reaches for this channel, as on an http channel |
| `resources` | string or object of string | yes |  | The size an instance runs on: one size name for a one-service spec, or a map from each service name to its size. The platform maps a size to Kubernetes resources and a price. A size may end in ``:resumable``: the platform may interrupt the instance and start it again, possibly elsewhere. |
| `entries` | list of [ContainerEntry](#containerentry) |  |  | Provisional: the URLs the instance is reached at |
| `environment` | object of object of string |  |  | Environment values per service of the instance spec, ``{service: {NAME: value}}``. A value may be, or contain, ``{{ params.NAME }}``: this channel's enrollment parameter, bound when the instance starts; or ``{{ enrollment.apikey }}``: an API key the platform makes for the enrollment with what the customer approved of ``customer_access_requests``, so the channel must make a required request. Overrides the same name in the spec. |
| `volumes` | object of [ScratchVolume](#scratchvolume) or [PersistVolume](#persistvolume) |  |  | How each named volume of the instance spec is backed, ``{volume: {type: persist, ...}}``; ``type`` is ``scratch`` (the default) or ``persist``. Each key must be a top-level volume of the spec. A volume not named here is scratch, so one file can back a channel that persists a volume and one that does not. |
<!-- /fields -->

### ContainerEntry

<!-- fields:ContainerEntry -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string | yes |  | Entry name, unique within the channel; a DNS label |
| `service` | string | yes |  | The Compose service that serves it |
| `port` | integer | yes |  | The service's container port |
| `path` | string |  |  | Path the entry opens at; starts with / |
| `auth` | one of `login`, `key`, `app` | yes |  | Who may reach it: the customer's login, a UnitySVC key, or no UnitySVC check (the app's own) |
<!-- /fields -->

### ScratchVolume

<!-- fields:ScratchVolume -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `type` | `scratch` |  | `scratch` | scratch, the default: temporary space whose files are not kept once the instance is replaced |
<!-- /fields -->

### PersistVolume

<!-- fields:PersistVolume -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `type` | `persist` | yes |  | persist: the files outlive the instance, kept in the customer's storage or home |
| `source` | string |  |  | Where the files live: ``{{ storage.path }}/<folder>`` (the instance's own folder in the customer's storage; default: a folder named like the volume) or ``{{ home.path }}/<folder>`` (a folder of the customer's home, which the customer must grant). Nothing else is accepted. |
| `mode` | one of `rw`, `ro` |  | `rw` | ``rw``: restored and copied back; ``ro``: restored only, never copied back |
| `exclude` | list of string |  |  | Globs, relative to the directory, that are neither restored nor copied back |
| `uid` | integer |  |  | Owner of the restored files; with gid, or neither |
| `gid` | integer |  |  | Group of the restored files; with uid, or neither |
<!-- /fields -->
