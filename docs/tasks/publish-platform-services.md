# Publish a pooled service

A pooled service is a service you resell: customers call it at a `/p` address
(for example `/p/llm` with `model="fast"`), and it routes each request to member
services that other sellers contribute. You publish it together with its
**member template**, the template other sellers instantiate to join it
([join a pooled service](../recipes/platform-member.md)). How platform
services work:
[pooled service](https://unitysvc.com/docs?audience=seller&topic=pooled-service).

## Who can publish

The platform accepts pooled services only from the UnitySVC Labs seller
account, and only while that account is a `trusted` or `partner` seller. An
upload from any other seller is refused. Every other seller takes part by
[joining](../recipes/platform-member.md) one.

## Layout

One folder per pooled service, under `pooled-services/<provider>/`:

```text
pooled-services/
└── labs/
    └── llm-fast/
        ├── provider.json
        ├── offering.json
        ├── listing.json            # declares the /p address
        ├── llm-fast.service.json   # written by upload
        └── member-template/
            ├── template.json
            ├── offering.json.j2
            ├── listing.json.j2
            ├── provider.json.j2
            └── template_id.json    # written by upload
```

- `provider.name` is the provider folder (`labs`); `offering.name` and
  `listing.name` are the folder path (`labs/llm-fast`).
- Every entry of the listing's `user_access_interfaces` points at
  `${API_GATEWAY_BASE_URL}/p/<route>`. The primary interface's `routing_key` is
  the address within that route, such as `{"model": "fast"}`.
- The member template's name is the folder name (`llm-fast`). It can read what
  the pooled service declares through the `pooled_service` variable instead
  of restating it, such as
  `"list_price": {{ pooled_service.list_price | tojson }}`.

The platform renders member templates itself, with a subset of Jinja: output,
`{% if %}`, `{% set %}`, conditional expressions, comparisons,
`and`/`or`/`not`, attribute and item access, literals and `~`; the filters
`tojson`, `default`, `length`, `lower`, `upper`, `trim`, `slugify`, `replace`
and `string`; and string methods such as `split`, `strip`, `startswith` and
`endswith`. Loops, macros, arithmetic, `%` and `.format` are refused at upload.

## Check and upload

Run from the repository root:

```bash
usvc seller specs validate
usvc seller specs upload                  # everything, pooled services included
usvc seller specs upload labs/llm-fast    # one pooled service
```

`specs validate` checks each pooled service folder's three files, its names,
its `/p` addresses and its member template: `template.json` needs a
`parameter_schema` with a `default` for every parameter, and the template must
render from those defaults, attaching no file. Ownership and address conflicts
are checked by the platform at upload. The ordinary service commands skip `pooled-services/`: it is never uploaded as an
ordinary service.

After an upload, the pooled service's id is written to
`<name>.service.json` and the member template's to
`member-template/template_id.json`. Commit both.

- With `<name>.service.json`, the upload updates that pooled service, even if
  its name or provider changed. Without it, your pooled service of that name
  is updated, or a new one is created.
- The member template is matched by name and version. `template_id.json` gives
  a new template its id, so every environment uses the same one.

## What happens on the platform

A pooled service cannot be tested until a member backs it, so there is no
submit, test and review. An upload applies at once:

| Seller | New pooled service | Change to an existing one |
|---|---|---|
| `partner` | live at once | applied at once |
| `trusted` | waits in `review` for the platform to activate it | applied at once |

Its members then decide its state: with no active member it is suspended; with
fewer than two providers whose prices fit it stays callable but is not listed;
from two such providers on it can be public. When the member template or the
pooled service's values change, existing members are rendered again from
their stored parameters.
