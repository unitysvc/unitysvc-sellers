A parameter is a value a customer types when enrolling, such as a zip code or a
webhook. The platform stores it with the enrollment and the gateway or your
container reads it on every use.

![Each customer enrolls with a zip code and gets their own address.](flow.svg)

Example:
[`trash-pickup-mine`](https://github.com/unitysvc-labs/unitysvc-services-trash-pickup/tree/main/services/specs/unitysvc-demo/trash-pickup-mine).
It is the [gateway service](/blog/sell-gateway-service) with one addition.

## Define and require one

Parameters belong to the **channel** that reads them, in `offering.json`:

```json
"upstream_access_config": {
  "default": {
    "access_method": "http",
    "api_key": "${ secrets.TRASH_API_KEY }",
    "base_url": "https://demo.unitysvc.dev/api/days/{{ params.zip }}",
    "params": {
      "schema": {
        "type": "object",
        "properties": {
          "zip": {"type": "string", "title": "Zip code", "pattern": "^[0-9]{5}$"}
        },
        "required": ["zip"]
      },
      "testing_defaults": {"zip": "78701"}
    }
  }
}
```

| Part | What it does |
|---|---|
| `schema.properties` | the fields of the enrollment form, as [JSON Schema](https://json-schema.org/understanding-json-schema/) |
| `title` | the field's label |
| `pattern`, `enum`, `minimum`, ... | what the customer may enter |
| `required` | the fields they must fill in |
| `default` on a property | pre-fills the form |
| `testing_defaults` | the values the platform tests with; **every required parameter needs one** |
| `{{ params.zip }}` | where the value is used |

Rules that commonly fail validation:

- A channel reads only the parameters its own `schema` declares.
- Every required parameter must be read, by its channel or by a document.
- `$ref` is not allowed in the schema.
- A listing declares no parameters.

## What the customer does

They enroll, fill in the zip code and get an address of their own,
`https://api.svcpass.com/e/<CODE>`. The platform provides it: the listing's
`user_access_interfaces` stays the same for everyone and may not read `params`.

![The service page asks for zip at enrollment](page.png)

## A secret parameter

For a key or token, mark it `writeOnly`. The value is saved as the customer's
secret, and the enrollment holds only a reference to it:

```json
"properties": {
  "api_key": {"type": "string", "writeOnly": true, "title": "Your API key"}
},
"required": ["api_key"]
```

Read it with `"api_key": "{{ params.api_key }}"`, and test it with
`"testing_defaults": {"api_key": "${ customer_secrets.TEST_API_KEY }"}`, after
storing a `TEST_API_KEY` secret of your own. See [secrets](/blog/sell-secrets).

## In a hosted app

A container reads a parameter through the channel's `environment`:

```json
"environment": {"reminder": {"ZIP_CODE": "{{ params.zip }}"}}
```

## Test

```bash
usvc seller specs validate
usvc seller specs run-tests acme/trash-mine
```

Both fill parameters from `testing_defaults`.

## More

- [Per-customer gateway recipe](https://unitysvc-sellers.readthedocs.io/en/latest/recipes/per-customer-gateway/).
- [Parameters reference](https://unitysvc-sellers.readthedocs.io/en/latest/reference/parameters/).
