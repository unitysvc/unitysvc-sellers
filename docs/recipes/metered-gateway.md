# Metered gateway (T2)

For an API customers call through the gateway with their UnitySVC key. The
gateway reaches your upstream with your key, or with the customer's own key or
endpoint. [How it works](https://unitysvc.com/docs?audience=seller&topic=metered-service)

## Platform features

One gateway channel and a listing interface customers call. With your key the
channel is `unbound`; when it reads the customer's key or endpoint from their
secrets it is `secret_bound`. That is a typical use of the platform's features,
not a type a spec declares. See [channel type](../reference/channels.md#channel-type).

## Files

```text
specs/acme/chat-api/          your key
├── provider.toml
├── offering.toml
└── listing.toml
specs/acme/chat-api-byok/     the customer's key
├── provider.toml
├── offering.toml
└── listing.toml
```

## Spec files

### Provider

=== "TOML"

    ```toml
    --8<-- "docs/examples/metered-gateway/specs/acme/chat-api/provider.toml"
    ```

    1.  The first segment of every service name: [provider names](../reference/names.md#provider-names).
    2.  An omitted status is `draft`, which upload refuses: [listing rules](../reference/listing.md#rules).

=== "JSON"

    ```json
    --8<-- "docs/examples/metered-gateway/json/specs/acme/chat-api/provider.json"
    ```

### Offering

=== "TOML"

    ```toml
    --8<-- "docs/examples/metered-gateway/specs/acme/chat-api/offering.toml"
    ```

    1.  The channel, keyed by its name: [channels](../reference/channels.md#upstream-access-config).
    2.  Where the gateway forwards calls: [HttpServer](../reference/channels.md#httpserver).
    3.  A secret of yours: [credentials](../reference/channels.md#credentials).

=== "JSON"

    ```json
    --8<-- "docs/examples/metered-gateway/json/specs/acme/chat-api/offering.json"
    ```

### Listing

=== "TOML"

    ```toml
    --8<-- "docs/examples/metered-gateway/specs/acme/chat-api/listing.toml"
    ```

    1.  The address customers call: [canonical interfaces](../reference/interfaces.md#canonical-user-access-interfaces).
    2.  A preset any seller may use: [connectivity tests](../reference/documents.md#connectivity-tests).

=== "JSON"

    ```json
    --8<-- "docs/examples/metered-gateway/json/specs/acme/chat-api/listing.json"
    ```

## With the customer's key {#customer-key}

The same service, calling the upstream with a key each customer stores as their
own secret. Only the offering's `api_key` differs.

### Provider {#customer-key-provider}

=== "TOML"

    ```toml
    --8<-- "docs/examples/metered-gateway/specs/acme/chat-api-byok/provider.toml"
    ```

    1.  The first segment of every service name: [provider names](../reference/names.md#provider-names).
    2.  An omitted status is `draft`, which upload refuses: [listing rules](../reference/listing.md#rules).

=== "JSON"

    ```json
    --8<-- "docs/examples/metered-gateway/json/specs/acme/chat-api-byok/provider.json"
    ```

### Offering {#customer-key-offering}

=== "TOML"

    ```toml
    --8<-- "docs/examples/metered-gateway/specs/acme/chat-api-byok/offering.toml"
    ```

    1.  The channel, keyed by its name: [channels](../reference/channels.md#upstream-access-config).
    2.  Where the gateway forwards calls: [HttpServer](../reference/channels.md#httpserver).
    3.  A secret of the customer's, which makes the channel `secret_bound`: [channel type](../reference/channels.md#channel-type).

=== "JSON"

    ```json
    --8<-- "docs/examples/metered-gateway/json/specs/acme/chat-api-byok/offering.json"
    ```

### Listing {#customer-key-listing}

=== "TOML"

    ```toml
    --8<-- "docs/examples/metered-gateway/specs/acme/chat-api-byok/listing.toml"
    ```

    1.  The address customers call: [canonical interfaces](../reference/interfaces.md#canonical-user-access-interfaces).
    2.  A preset any seller may use: [connectivity tests](../reference/documents.md#connectivity-tests).

=== "JSON"

    ```json
    --8<-- "docs/examples/metered-gateway/json/specs/acme/chat-api-byok/listing.json"
    ```

## With the customer's endpoint {#customer-endpoint}

When each customer runs the server, read its address from their secrets too:

```toml
[upstream_access_config.default]
base_url = "${ customer_secrets.ACME_BASE_URL }"
api_key = "${ customer_secrets.ACME_API_KEY }"
```

The customer's key and the customer's endpoint are both `secret_bound`: the
platform does not tell them apart. A server the customer enters when enrolling,
as a parameter, is the [per-customer gateway](per-customer-gateway.md) pattern
instead.

## What to change

- Names, `summary`, `description` and the provider fields, as in every recipe.
- `base_url`: your upstream. `api_key`: the name of your secret, or of the
  secret customers store.
- Add a `list_price` to the listing: see [price types](../reference/pricing.md#price-types).
  A service with several channels can price each one: see
  [prices per channel](../reference/pricing.md#channel-based-pricing-channel).
- For a channel on your key, name your provider account's limits with
  `rate_limit_refs`: see [rate limits](../reference/provider.md#provider-account-rate-limit-refs).
- An `s3`, `smtp` or `mcp` upstream takes another channel model: see
  [choosing the channel model](../reference/channels.md#access-method) and
  [rules by gateway](../reference/interfaces.md#rules-by-gateway).

## How to test

Locally, a `${ secrets.X }` or `${ customer_secrets.X }` reference is read from
the environment variable `X`:

```bash
export ACME_API_KEY=...
usvc seller specs validate
usvc seller specs run-tests acme/chat-api
```

At the platform, store the key as your secret before you upload, then run the
platform's test:

```bash
usvc seller secrets set ACME_API_KEY
usvc seller specs upload acme/chat-api
usvc seller services run-tests acme/chat-api
usvc seller services submit acme/chat-api
```

A `${ customer_secrets.X }` written without `??` needs a secret of yours with the
same name, `X`, for testing: the platform's test has no customer, so it reads
yours in its place. With `?? default` the default is used when the secret is
missing.

The customer-key example is tested the same way, with the same secret name:

```bash
export ACME_API_KEY=...
usvc seller specs run-tests acme/chat-api-byok
usvc seller secrets set ACME_API_KEY
usvc seller specs upload acme/chat-api-byok
usvc seller services run-tests acme/chat-api-byok
usvc seller services submit acme/chat-api-byok
```

Upload leaves the service a `draft`. `services submit` sends it for review: it
is `pending` while the platform runs its tests, then `review` (awaiting
approval) or `active`, or `rejected`.

## Links

- [Element map](../choose/element-map.md): the T2 and T2 customer key columns.
- [Channels](../reference/channels.md), [Interfaces](../reference/interfaces.md),
  [Pricing](../reference/pricing.md).
