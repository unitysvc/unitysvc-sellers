# Groups and promotions

A service group collects services by rule, and a promotion changes what
customers pay for a set of services. Each is one file: `groups/*.json` or
`*.toml` (schema `service_group_v1`), and `promotions/*.json` or `*.toml`
(schema `promotion_v1`), uploaded with `usvc seller groups upload` and
`usvc seller promotions upload` from the directory that holds them (sellers
`src/unitysvc_sellers/upload.py`, `upload_promotions`, `upload_groups`). Both
upserts match on `name`.
Citations name the file and function in unitysvc-core <!-- core-version -->0.3.31<!-- /core-version --> (core). A rule marked *checked at upload* is applied by the platform when you upload, not by `usvc seller specs validate`.

## Service groups {#service-groups}

### ServiceGroupV1

<!-- fields:ServiceGroupV1 -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string | yes |  | URL-friendly slug, unique per owner (e.g., 'my-llm-services'). Lowercase ASCII alphanumeric plus '-' / '_', must start with a letter or digit. Used as the public identifier in customer SDK paths, so changing it is a breaking change for callers. |
| `display_name` | string | yes |  | Human-readable name for UI display |
| `description` | string |  |  | Detailed description of the group |
| `status` | one of `draft`, `active`, `private`, `archived` |  | `draft` | Group status (draft, active, private, archived) |
| `owner_type` | one of `platform`, `seller`, `customer` |  | `platform` | Type of owner (platform, seller, customer) |
| `owner_id` | string |  |  | Owner ID (UUID string). For platform groups, the backend fills in the platform-superuser ID when omitted; for seller/customer groups it must be supplied. |
| `group_type` | one of `category`, `collection`, `open`, `keyed` |  | `category` | Backend-derived group type: category (browse-only parent), collection (not routable), open (routable keyless fanout), or keyed (routable by key). |
| `parent_group_name` | string |  |  | Parent group name for hierarchy (resolved to ancestor_path by the backend). Must itself be a valid group slug. |
| `membership_rules` | object |  |  | Rules for automatic service membership. Format: {"expression": "&lt;python_expression&gt;"} Available variables: service_id, seller_id, provider_id, seller_name, provider_name, name, display_name, service_type, status, listing_type, tags, is_featured |
| `access_interface_data_template` | string |  |  | Jinja2 template that renders to a user access interface (JSON) when populated with service data. Used by admin to auto-generate group-scoped access interfaces. |
| `sort_order` | integer |  | `0` | Display order within parent level |
<!-- /fields -->

- `name` and `parent_group_name` are slugs: lowercase letters, digits, `-`
  and `_`, starting with a letter or digit, at most 100 characters (core
  `models/service_group_data.py`, `_GROUP_NAME_PATTERN`).
- A new seller group with no `parent_group_name` goes under your root group,
  and is created `private`. Updating a group by name changes its
  `display_name`, `description`, `membership_rules` and `sort_order` (checked
  at upload).

```json
{
    "name": "my-llm-services",
    "display_name": "My LLM Services",
    "membership_rules": {"expression": "service_type == 'llm'"}
}
```

`membership_rules.expression` is evaluated against each service. Its names are
`service_id`, `seller_id`, `provider_id`, `seller_name`, `provider_name`,
`name`, `display_name`, `service_type`, `status`, `listing_type`, `tags` and
`is_featured` (core `models/service_group_data.py`, `membership_rules`). A seller's group matches only that
seller's services.

## Promotions {#promotions}

### PromotionV1

<!-- fields:PromotionV1 -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string | yes |  | Display name of the promotion (unique per seller) |
| `description` | string |  |  | Human-readable description |
| `scope` | object |  |  | Customer and service targeting. null = all customers, all services (blanket promotion). |
| `pricing` | object | yes |  | Pricing specification (e.g., multiply, constant, add) |
| `apply_at` | one of `request`, `statement` |  | `request` | When to apply: 'request' or 'statement' |
| `priority` | integer |  | `0` | Higher priority rules are applied first |
| `status` | one of `draft`, `active`, `paused` |  | `draft` | Lifecycle status: draft, active, paused |
| `expires_at` | date-time |  |  | When the promotion expires (code-based only) |
| `max_uses` | integer |  |  | Maximum total redemptions (code-based only) |
<!-- /fields -->

`pricing` is a price applied to the running charge, and must be one the
pricing engine accepts (checked at upload). To take a share off, scale
`customer_charge` with an `expr`: `{"type": "expr", "expr": "customer_charge * 0.80"}`
is 20% off. A `multiply` needs a `base`, so `{"type": "multiply", "factor": "0.80"}`
alone is refused.

`scope` chooses who and what (applied at upload):

| `scope` key | Value | Effect |
|---|---|---|
| `customers` | omitted or `"*"` | every customer |
| | `{"code": "SUMMER"}` | customers who redeem the code |
| | `{"code": "{{ promotion_code(8) }}"}` | a generated code of that length, kept across uploads |
| | `{"subscription": "<tier>"}` | customers on a plan tier |
| | a list of customer ids | those customers, with a generated code |
| `service_groups` | a list of your group names | the services in those groups |
| `services` | a list of service names | those services, through a group made for the promotion |
| neither | | all your services |

- Developer sellers cannot create or change promotions (checked at upload).
- A new promotion may cover only services whose payout is a revenue share
  (checked at upload).
