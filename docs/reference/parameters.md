# Parameters {#enrollment-parameters}

A channel's `params` declares the values the enrolling customer fills in. The
channel reads each one as `{{ params.NAME }}`, which makes it an
[`enrollable` channel](channels.md#channel-type). Parameters belong to the
channel that reads them; a listing declares none. Citations name the file and function in
unitysvc-core <!-- core-version -->0.3.28<!-- /core-version --> (core).

### ChannelParams

<!-- fields:ChannelParams -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `schema` | object | yes |  | JSON Schema of the parameters; a property's own `default` pre-fills the customer's form |
| `ui_schema` | object |  |  | Form hints (rjsf uiSchema) |
| `testing_defaults` | object |  |  | The values the platform tests the channel with; every required parameter needs one |
<!-- /fields -->

## Rules {#rules}

`specs validate` checks each channel's parameters (core
`parameter_usage.py`, `validate_channel_parameters`):

- A channel that reads `{{ params.* }}` declares `params`.
- `params` has only the keys `schema`, `ui_schema` and `testing_defaults`
  (`parameter_usage.py`, `CHANNEL_PARAMS_FIELDS`).
- `schema` is a JSON Schema object, valid under Draft 7, and self-contained:
  no `$ref`.
- A channel reads only the parameters its `schema` declares.
- Every required parameter has a value in `testing_defaults`, which the
  platform tests the channel with, and `testing_defaults` validate against the
  schema.

Each required parameter must also be read, by its own channel or by the
content of a document; another channel's use does not count. A deprecated
offering or listing is exempt (core `parameter_usage.py`, `validate_required_parameter_usage`).

A listing's `user_parameters_schema` is refused: declare the parameters in the
`params` of the channel that reads them (same function).

## Secret parameters {#secret-parameters}

A parameter of `"type": "string"` with `"writeOnly": true` is a secret
parameter. The platform saves the value the customer gives as one of their
secrets, and the enrollment holds a `${ customer_secrets.NAME }` reference in
its place. `"format": "password"` only masks the input, and its value is kept
as given (core `parameter_usage.py`, `secret_parameters`).

A channel's `api_key` may be exactly `{{ params.NAME }}` only when `NAME` is a
secret parameter (core `validator.py`, `validate_api_key_secrets`).

```json
{
    "params": {
        "schema": {
            "type": "object",
            "required": ["api_key"],
            "properties": {
                "api_key": {"type": "string", "writeOnly": true, "title": "Your API key"}
            }
        },
        "testing_defaults": {"api_key": "${ customer_secrets.TEST_API_KEY }"}
    },
    "base_url": "https://api.example.com/v1",
    "api_key": "{{ params.api_key }}"
}
```

Write a secret parameter's test value as `${ customer_secrets.NAME }`, the form
an enrollment holds; in the platform's tests it reads your own secret `NAME`.
A parameter value that names one of your secrets (`${ secrets.NAME }`) passes
`specs validate` and upload, but the gateway refuses it, in the platform's tests
as for a customer, so `services run-tests` fails.

## Templates a channel may read {#template-values}

`specs validate` renders a channel with these values, using `testing_defaults`
for its parameters (core `validator.py`, `_secret_reference_errors`):

| Form | Value |
|---|---|
| `{{ params.NAME }}` | The enrollment's parameter `NAME`. |
| `{{ enrollment.code }}`, `{{ enrollment.id }}` | The enrollment's code and id. |
| `{{ routing_vars.NAME }}` | The listing's `service_options.routing_vars.NAME`. |
| `${ secrets.NAME }`, `${ customer_secrets.NAME ?? default }` | Your secrets and the customer's. |

A container channel's `environment` is narrower: see
[Container channels](channels.md#container-channels).
