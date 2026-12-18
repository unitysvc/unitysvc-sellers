# External listing (T1)

For a product customers sign up for, use and pay for at your own site. UnitySVC
lists it so people and agents can find it.
[How it works](https://unitysvc.com/docs?audience=seller&topic=external-service)

## Platform features

The offering declares no channel and gives product links. That is a typical use
of the platform's features, not a type a spec declares: add a channel and the
same service becomes another pattern.

## Files

```text
specs/acme/notes-app/
├── provider.toml
├── offering.toml
└── listing.toml
```

## Spec files

### Provider

=== "TOML"

    ```toml
    --8<-- "docs/examples/external-listing/specs/acme/notes-app/provider.toml"
    ```

    1.  The first segment of every service name: [provider names](../reference/names.md#provider-names).
    2.  An omitted status is `draft`, which upload refuses: [listing rules](../reference/listing.md#rules).

=== "JSON"

    ```json
    --8<-- "docs/examples/external-listing/json/specs/acme/notes-app/provider.json"
    ```

### Offering

=== "TOML"

    ```toml
    --8<-- "docs/examples/external-listing/specs/acme/notes-app/offering.toml"
    ```

    1.  The product's own name, not the service name: [offering rules](../reference/offering.md#rules).
    2.  Needed when the offering has no channel: [external apps](../reference/offering.md#external-apps).

=== "JSON"

    ```json
    --8<-- "docs/examples/external-listing/json/specs/acme/notes-app/offering.json"
    ```

### Listing

=== "TOML"

    ```toml
    --8<-- "docs/examples/external-listing/specs/acme/notes-app/listing.toml"
    ```

    1.  The service name: [names](../reference/names.md#the-service-name-is-listingname).
    2.  Set `ready` in all three files: [listing rules](../reference/listing.md#rules).

=== "JSON"

    ```json
    --8<-- "docs/examples/external-listing/json/specs/acme/notes-app/listing.json"
    ```

## What to change

- The provider `name`, `contact_email` and `homepage`, and the folder name to match.
- The offering `name`, `summary` and `description`.
- `details.links`: your product's pages, with `homepage` among them. See
  [product links](../reference/offering.md#product-links) for the limits.
- The listing `name`: `<provider>/<service>`, the folder path under `specs/`.

The listing has no `list_price` and no `user_access_interfaces`: an offering
without a channel may not have them.

## How to test

```bash
usvc seller specs validate
usvc seller specs run-tests acme/notes-app
usvc seller specs upload acme/notes-app --submit
```

There is no connectivity test to write. `specs run-tests` checks that each
product link answers.

`--submit` sends the service for review as it uploads: it is `pending` while
the platform runs its checks, then `review` (awaiting approval) or `active`, or
`rejected`.

## Links

- [Element map](../choose/element-map.md): the T1 column.
- [Offering](../reference/offering.md), [Listing](../reference/listing.md),
  [Provider](../reference/provider.md).
