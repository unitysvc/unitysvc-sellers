# Promotions, Groups & Secrets

Three smaller domains round out a seller catalog. Each has its own CLI command
group and SDK namespace. Promotions and groups are **authored as files and
uploaded** (like specs); secrets live **only on the platform**.

## Promotions

A **promotion** is a price rule that discounts your services for customers. You
author a JSON or TOML file in `promotions/` (keyed by its `name`) and upload it;
you then activate or pause it remotely. For example, `promotions/launch-week.json`
(its `scope` says which services the promotion applies to):

```json
{
    "name": "launch-week",
    "description": "20% off my LLM services",
    "scope": { "service_groups": ["my-llm-services"] },
    "pricing": { "type": "expr", "expr": "customer_charge * 0.80" },
    "apply_at": "request",
    "priority": 100,
    "status": "paused"
}
```

Upload, then manage status:

```bash
usvc seller promotions upload               # every file in promotions/ (no dry run)
usvc seller promotions list
usvc seller promotions show launch-week
usvc seller promotions activate launch-week # status → active
usvc seller promotions pause    launch-week # status → paused
usvc seller promotions delete   launch-week
```

Key fields: `scope` (which services), `pricing` (the discount), `apply_at`,
`priority`, `expires_at`, `max_uses`. Full reference in
[Groups and promotions](../reference/service-group.md#promotions).

## Service groups

A **service group** bundles related services behind one addressable path
(`/g/<group>`), so a customer can call the group and the platform routes to a
member. You author a JSON or TOML file in `groups/` and upload it, such as
`groups/my-llm-services.json`:

```json
{
    "name": "my-llm-services",
    "display_name": "My LLM services",
    "membership_rules": { "expression": "service_type == 'llm'" },
    "status": "active"
}
```

```bash
usvc seller groups upload      # every file in groups/ (no dry run)
usvc seller groups list
usvc seller groups show my-llm-services
usvc seller groups delete my-llm-services
```

Key fields: `membership_rules` (which services join),
`parent_group_name`, `access_interface_data_template`, `sort_order`. The
platform derives `group_type`. See
[Groups and promotions](../reference/service-group.md#service-groups). A **PlatformService** (`/p/<capability>`) is
platform-managed — see [Service Templates](../service-templates.md#2-platform-services-opt-in-through-the-template).

## Secrets

A **secret** is a named value (an upstream API key) stored on the platform and
referenced **by name** from your specs and params — the raw value never appears
in your files or commands.

```bash
usvc seller secrets set UPSTREAM_API_KEY     # create or rotate (idempotent); prompts for the value
usvc seller secrets list                     # metadata only — values are never returned
usvc seller secrets show UPSTREAM_API_KEY
usvc seller secrets delete UPSTREAM_API_KEY  # services referencing it will stop resolving
```

Reference a secret from a service by name, using the namespace that declares who
owns it (see [the customer's key](../recipes/metered-gateway.md#customer-key)):

- `${ secrets.UPSTREAM_API_KEY }` — a **seller-owned** secret (managed services).
- `${ customer_secrets.UPSTREAM_API_KEY }` — a **customer-owned** secret (BYOK).

When [instantiating a template](create-from-template.md), a secret-typed
parameter takes the **secret name**, not the value — so create the secret first.

## SDK

All three are available as SDK namespaces: `client.promotions`, `client.groups`,
`client.secrets`. See the [SDK Guide](../sdk-guide.md).
