# Templates inside request transformers

Moved from the old tech note on user access interface templates. It describes
how the gateway renders a channel, which the gateway's code decides; that code
is not in this repository, and this note has not been checked against it.

## Templates inside transformers

The gateway renders `{{ params.* }}`, `{{ enrollment.* }}`, `{{ routing_vars.* }}`, `{{ path.* }}` and `{{ service_name }}` across the **whole** selected channel at request time, `request_transformer` included. After rendering, any `{{ … }}` left in the channel makes it unroutable: the gateway treats it as an unsatisfied template rather than forward it.

So a transformer that needs its own per-request template (a `body_transformer` reading `_body`, for example) must not use `{{ … }}` for it. Use the transformer engine's raw-output tags `{* … *}` instead, with `_escape_json(...)` where the value lands inside a JSON string:

```json
{
    "upstream_access_config": {
        "default": {
            "access_method": "http",
            "base_url": "https://api.example.com/{{ enrollment.code }}",
            "api_key": "${ secrets.UPSTREAM_KEY }",
            "request_transformer": {
                "body_transformer": {
                    "request": {
                        "input_format": "json",
                        "template": "{\"title\":{* _escape_json(_body.title or \"\") *}}"
                    }
                }
            }
        }
    }
}
```

Here the gateway renders `{{ enrollment.code }}` in `base_url` and leaves the `{* … *}` tags for the transformer engine.
