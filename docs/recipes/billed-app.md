# Billed app (T6)

For an app that runs outside UnitySVC and charges customers per report, job or
other unit through UnitySVC billing.
[How it works](https://unitysvc.com/docs?audience=seller&topic=me-bound-service)

!!! note "Who can publish it"
    Today only trusted or partner sellers can publish this pattern. Its
    connectivity test is a script of your own, since no preset tests a
    `me_bound` channel, and only those sellers may upload one.

## Platform features

The `me_bound` channel of an [app using Me services](me-services-app.md) (T5),
asking for `service:bill`, with a list price for each unit you charge. That is a
typical use of the platform's features, not a type a spec declares. Without
access requests the service has no channel and is specified like an
[external listing](external-listing.md) (T1).

## Files

```text
specs/acme/reports/
├── provider.toml
├── offering.toml
├── listing.toml
└── connectivity.py
```

## Spec files

### Provider

=== "TOML"

    ```toml
    --8<-- "docs/examples/billed-app/specs/acme/reports/provider.toml"
    ```

    1.  The first segment of every service name: [provider names](../reference/names.md#provider-names).
    2.  An omitted status is `draft`, which upload refuses: [listing rules](../reference/listing.md#rules).

=== "JSON"

    ```json
    --8<-- "docs/examples/billed-app/json/specs/acme/reports/provider.json"
    ```

### Offering

=== "TOML"

    ```toml
    --8<-- "docs/examples/billed-app/specs/acme/reports/offering.toml"
    ```

    1.  Asks the customer to let you charge them: [customer access requests](../reference/exports.md#customer-access-requests).
    2.  Optional: publishing does not need it. [Options](../reference/exports.md#options).
    3.  What you are paid: [revenue_share](../reference/pricing.md#revenuesharepricedata).

=== "JSON"

    ```json
    --8<-- "docs/examples/billed-app/json/specs/acme/reports/offering.json"
    ```

### Listing

=== "TOML"

    ```toml
    --8<-- "docs/examples/billed-app/specs/acme/reports/listing.toml"
    ```

    1.  How many enrollments one customer may hold: [service options](../reference/listing.md#service-options).
    2.  The price of one unit you charge: [step](../reference/pricing.md#steppricedata).
    3.  Every `me_bound` channel needs a test that runs for it: [connectivity tests](../reference/documents.md#connectivity-tests).

=== "JSON"

    ```json
    --8<-- "docs/examples/billed-app/json/specs/acme/reports/listing.json"
    ```

### Connectivity test

```python
--8<-- "docs/examples/billed-app/specs/acme/reports/connectivity.py"
```

The test passes when it exits 0.

## What a charge costs

The listing price is a `step` price: a charge of some number of units costs
that number times `price`. "per report" is only the `description` the customer
reads; it does not change how a charge is priced.

Only the first access request, for `service:bill`, is needed to publish. The
second, reading the customer's address, is an example of what an app may also
ask for.

## What to change

- Names, `summary`, `description` and the provider fields, as in every recipe.
- `list_price`: the price of one unit, and a `description` naming the unit.
- `payout_price`: what you are paid of each charge.
- The `service:me` request: replace it with what your app uses, or remove it.
- `connectivity.py`: check your own app, at `APP_URL`.

## How to test

```bash
usvc seller specs validate
usvc seller specs run-tests acme/reports
usvc seller specs upload acme/reports
usvc seller services run-tests acme/reports
```

`specs run-tests` runs `connectivity.py` on your machine. The platform runs it
too, after upload.

## Links

- [Element map](../choose/element-map.md): the T6 column.
- [Exports and access requests](../reference/exports.md),
  [Pricing](../reference/pricing.md).
