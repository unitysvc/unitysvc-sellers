# Per-customer gateway (T3)

For an API where each customer enrolls with their own settings, such as a folder
or a webhook, which decide where the gateway sends their calls.
[How it works](https://unitysvc.com/docs?audience=seller&topic=metered-service)

## Platform features

One gateway channel that reads enrollment parameters, which makes it
`enrollable`, and a listing interface customers call. That is a typical use of
the platform's features, not a type a spec declares. See
[channel type](../reference/channels.md#channel-type).

## Files

```text
specs/acme/file-drop/
├── provider.toml
├── offering.toml
└── listing.toml
```

## Spec files

### Provider

=== "TOML"

    ```toml
    --8<-- "docs/examples/per-customer-gateway/specs/acme/file-drop/provider.toml"
    ```

    1.  The first segment of every service name: [provider names](../reference/names.md#provider-names).
    2.  An omitted status is `draft`, which upload refuses: [listing rules](../reference/listing.md#rules).

=== "JSON"

    ```json
    --8<-- "docs/examples/per-customer-gateway/json/specs/acme/file-drop/provider.json"
    ```

### Offering

=== "TOML"

    ```toml
    --8<-- "docs/examples/per-customer-gateway/specs/acme/file-drop/offering.toml"
    ```

    1.  Reads the enrolling customer's parameter: [templates a channel may read](../reference/parameters.md#template-values).
    2.  A secret of yours: [credentials](../reference/channels.md#credentials).
    3.  What the customer fills in when enrolling: [ChannelParams](../reference/parameters.md#channelparams).
    4.  The values the channel is tested with: [parameter rules](../reference/parameters.md#rules).

=== "JSON"

    ```json
    --8<-- "docs/examples/per-customer-gateway/json/specs/acme/file-drop/offering.json"
    ```

### Listing

=== "TOML"

    ```toml
    --8<-- "docs/examples/per-customer-gateway/specs/acme/file-drop/listing.toml"
    ```

    1.  The address customers call: [canonical interfaces](../reference/interfaces.md#canonical-user-access-interfaces).
    2.  A preset any seller may use: [connectivity tests](../reference/documents.md#connectivity-tests).

=== "JSON"

    ```json
    --8<-- "docs/examples/per-customer-gateway/json/specs/acme/file-drop/listing.json"
    ```

## What to change

- Names, `summary`, `description` and the provider fields, as in every recipe.
- `params.schema`: the settings you ask for, as JSON Schema. Give every
  required parameter a value in `testing_defaults`.
- `base_url`: where each customer's calls go, built from their parameters.
  A key the customer enters when enrolling is a
  [secret parameter](../reference/parameters.md#secret-parameters). A server
  the customer runs and enters the same way makes `base_url` a parameter too.
- Add a `list_price` to the listing: see [price types](../reference/pricing.md#price-types).
- To limit how many enrollments one customer may hold, set
  `service_options.enrollment` in the listing: see
  [service options](../reference/listing.md#service-options).

The listing's interface is the same for every customer: it may not read
`params` or `enrollment`. Each enrollment is also reached at its own address,
which the platform provides. See
[canonical interfaces](../reference/interfaces.md#canonical-user-access-interfaces).

## How to test

```bash
export ACME_API_KEY=...
usvc seller specs validate
usvc seller specs run-tests acme/file-drop
usvc seller secrets set ACME_API_KEY
usvc seller specs upload acme/file-drop
usvc seller services run-tests acme/file-drop
usvc seller services submit acme/file-drop
```

Both runs fill the parameters from `testing_defaults`.

Upload leaves the service a `draft`. `services submit` sends it for review: it
is `pending` while the platform runs its tests, then `review` (awaiting
approval) or `active`, or `rejected`.

## Links

- [Element map](../choose/element-map.md): the T3 column.
- [Parameters](../reference/parameters.md), [Channels](../reference/channels.md),
  [Interfaces](../reference/interfaces.md).
