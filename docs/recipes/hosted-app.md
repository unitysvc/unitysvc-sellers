# Hosted app (T4)

For an app that ships as containers: UnitySVC runs a private copy for each
customer who enrolls, and the customer opens its own address.
[How it works](https://unitysvc.com/docs?audience=seller&topic=container-service)

## Platform features

One container channel, which runs the offering's Compose file, priced from the
platform's cost of its size. That is a typical use of the platform's features,
not a type a spec declares. See
[container channels](../reference/channels.md#container-channels).

## Files

```text
specs/acme/web-app/
├── provider.toml
├── offering.toml
├── listing.toml
└── compose.yaml
```

## Spec files

### Provider

=== "TOML"

    ```toml
    --8<-- "docs/examples/hosted-app/specs/acme/web-app/provider.toml"
    ```

    1.  The first segment of every service name: [provider names](../reference/names.md#provider-names).
    2.  An omitted status is `draft`, which upload refuses: [listing rules](../reference/listing.md#rules).

=== "JSON"

    ```json
    --8<-- "docs/examples/hosted-app/json/specs/acme/web-app/provider.json"
    ```

### Offering

=== "TOML"

    ```toml
    --8<-- "docs/examples/hosted-app/specs/acme/web-app/offering.toml"
    ```

    1.  The Compose file every container channel runs: [instance specs](../reference/documents.md#instance-specs).
    2.  [Container channels](../reference/channels.md#container-channels).
    3.  The size an instance runs on: [ContainerChannel](../reference/channels.md#containerchannel).
    4.  An address the instance is reached at: [ContainerEntry](../reference/channels.md#containerentry).

=== "JSON"

    ```json
    --8<-- "docs/examples/hosted-app/json/specs/acme/web-app/offering.json"
    ```

### Listing

=== "TOML"

    ```toml
    --8<-- "docs/examples/hosted-app/specs/acme/web-app/listing.toml"
    ```

    1.  The platform's cost of the channel's size: [base_cost](../reference/pricing.md#basecostpricedata).
    2.  A preset any seller may use: [connectivity tests](../reference/documents.md#connectivity-tests).

=== "JSON"

    ```json
    --8<-- "docs/examples/hosted-app/json/specs/acme/web-app/listing.json"
    ```

### Compose file

```yaml
--8<-- "docs/examples/hosted-app/specs/acme/web-app/compose.yaml"
```

The image is a tag, not a digest, so `usvc seller specs validate` warns that it
is not pinned. Write `name:tag@sha256:<digest>` to run exactly the image you
tested.

## Price

A bare `base_cost` is the platform's cost and nothing more: at that price you
earn nothing, whatever your `payout_price`. For a margin, compose a price
around it, such as `multiply` with a `factor` and `base_cost` as its `base`, and
add a `payout_price`. A seller registered as a developer must list at cost, with
a zero payout (checked at upload). See
[base_cost](../reference/pricing.md#basecostpricedata).

The price must cover the platform's cost of the channel's size. That floor is
checked at upload, not by `specs validate`.

## What to change

- Names, `summary`, `description` and the provider fields, as in every recipe.
- `compose.yaml`: only named volumes may be mounted; a bind mount or host path
  is refused. `env_file` is ignored with a warning: give those values in the
  channel's `environment`. See [instance specs](../reference/documents.md#instance-specs).
- `resources` and `entries`: see [ContainerChannel](../reference/channels.md#containerchannel).
- Mounted volumes are scratch space. To keep files between runs, persist one:
  see [persistent storage](../reference/channels.md#persistent-storage).

A container channel cannot share an offering with other channels (checked at
upload).

## How to test

```bash
usvc seller specs validate
usvc seller specs run-tests acme/web-app
usvc seller specs upload acme/web-app
usvc seller services run-tests acme/web-app
usvc seller services submit acme/web-app
```

`specs run-tests` needs Docker: it pulls the images, starts the services on a
private network, fetches each entry, and removes the containers. It does not
reproduce the platform's cluster or its disk limits. `services run-tests` runs
the connectivity test on the platform against your own instance of the
service, and stops that instance afterwards, whatever the result.

Upload leaves the service a `draft`. `services submit` sends it for review: it
is `pending` while the platform runs its tests, then `review` (awaiting
approval) or `active`, or `rejected`.

## Links

- [Element map](../choose/element-map.md): the T4 column.
- [Channels](../reference/channels.md#container-channels),
  [Documents](../reference/documents.md#instance-specs),
  [Pricing](../reference/pricing.md#basecostpricedata).
