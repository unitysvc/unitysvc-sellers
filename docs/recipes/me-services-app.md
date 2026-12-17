# App using Me services (T5)

For an app that runs outside UnitySVC, charges nothing through it, and asks to
use a customer's Me services, such as their profile, files or notifications.
[How it works](https://unitysvc.com/docs?audience=seller&topic=off-gateway-app)

!!! note "Who can publish it"
    Today only trusted or partner sellers can publish this pattern. Its
    connectivity test is a script of your own, since no preset tests a
    `me_bound` channel, and only those sellers may upload one.

## Platform features

One `me_bound` channel with no endpoint: it holds what the customer is asked to
approve when enrolling. That is a typical use of the platform's features, not a
type a spec declares. See [channel type](../reference/channels.md#channel-type).

An app that requests no access has no channel, and is specified like an
[external listing](external-listing.md) (T1).

## Files

```text
specs/acme/digest/
├── provider.toml
├── offering.toml
├── listing.toml
└── connectivity.py
```

## Spec files

### Provider

=== "TOML"

    ```toml
    --8<-- "docs/examples/me-services-app/specs/acme/digest/provider.toml"
    ```

    1.  The first segment of every service name: [provider names](../reference/names.md#provider-names).
    2.  An omitted status is `draft`, which upload refuses: [listing rules](../reference/listing.md#rules).

=== "JSON"

    ```json
    --8<-- "docs/examples/me-services-app/json/specs/acme/digest/provider.json"
    ```

### Offering

=== "TOML"

    ```toml
    --8<-- "docs/examples/me-services-app/specs/acme/digest/offering.toml"
    ```

    1.  What the customer approves when enrolling: [customer access requests](../reference/exports.md#customer-access-requests).
    2.  Narrows what is granted: [customer access requests](../reference/exports.md#customer-access-requests).

=== "JSON"

    ```json
    --8<-- "docs/examples/me-services-app/json/specs/acme/digest/offering.json"
    ```

### Listing

=== "TOML"

    ```toml
    --8<-- "docs/examples/me-services-app/specs/acme/digest/listing.toml"
    ```

    1.  Every `me_bound` channel needs a test that runs for it: [connectivity tests](../reference/documents.md#connectivity-tests).
    2.  Your script, next to the spec: [DocumentData](../reference/documents.md#documentdata).

=== "JSON"

    ```json
    --8<-- "docs/examples/me-services-app/json/specs/acme/digest/listing.json"
    ```

### Connectivity test

```python
--8<-- "docs/examples/me-services-app/specs/acme/digest/connectivity.py"
```

The test passes when it exits 0.

## What to change

- Names, `summary`, `description` and the provider fields, as in every recipe.
- `customer_access_requests`: what your app uses. See
  [customer access requests](../reference/exports.md#customer-access-requests).
- `connectivity.py`: point `APP_URL` at your own app.

## How to test

```bash
usvc seller specs validate
usvc seller specs run-tests acme/digest
usvc seller specs upload acme/digest
usvc seller services run-tests acme/digest
usvc seller services submit acme/digest
```

`specs run-tests` runs `connectivity.py` on your machine. The platform runs it
too, after upload.

Upload leaves the service a `draft`. `services submit` sends it for review: it
is `pending` while the platform runs its tests, then `review` (awaiting
approval) or `active`, or `rejected`.

## Links

- [Element map](../choose/element-map.md): the T5 column.
- [Exports and access requests](../reference/exports.md),
  [Documents](../reference/documents.md#connectivity-tests).
