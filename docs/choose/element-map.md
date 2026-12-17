<!-- Generated from docs/element-map.yaml by scripts/docs_tools/element_map.py; do not edit. -->

# Element map

Which file each spec element goes in, and whether each service pattern needs it.

## Patterns

The patterns are typical ways of using the platform's features, not types the spec declares.

| | Pattern | Features used |
|---|---|---|
| T1 | ads only | no channel; product links |
| T2 | metered gateway | gateway channel with your key (`unbound`) |
| T2 customer key | metered gateway, customer's key | T2 with the customer's key or endpoint (`secret_bound`) |
| T3 | per-customer gateway | `enrollable` channel with parameters |
| T4 | hosted app | container channel |
| T5 | Me services app | `me_bound` channel without endpoint; no channel if no access is requested |
| T6 | billed app | T5's channel requesting `service:bill`, with prices |
| T7 | human services | T6 plus `resource:room` |

## Elements

- **required**: a service of this pattern is not published without it.
- **typical**: the pattern's example sets it, but nothing refuses a service without it.
- **optional**: allowed, not needed.
- **not allowed**: a service of this pattern that sets it is refused.
- **not used**: allowed, but the pattern does without it; the note says what adding it changes.
- **(publish)**: `usvc seller specs validate` passes; upload or submit refuses.

`channel.<field>` is a field of one channel, in the offering's `upstream_access_config`.
A spec that passes `usvc seller specs validate` and fits this map may still be refused on upload,
for example by rules that need platform data.

| Element | File | T1 | T2 | T2 customer key | T3 | T4 | T5 (1) | T6 | T7 | Reference |
|---|---|---|---|---|---|---|---|---|---|---|
| `provider.name` | provider | required | required | required | required | required | required | required | required | [reference/provider.md](../reference/provider.md) |
| `provider.display_name` | provider | optional | optional | optional | optional | optional | optional | optional | optional | [reference/provider.md](../reference/provider.md) |
| `provider.contact_email` | provider | required | required | required | required | required | required | required | required | [reference/provider.md](../reference/provider.md) |
| `provider.secondary_contact_email` | provider | optional | optional | optional | optional | optional | optional | optional | optional | [reference/provider.md](../reference/provider.md) |
| `provider.homepage` | provider | required | required | required | required | required | required | required | required | [reference/provider.md](../reference/provider.md) |
| `provider.description` | provider | optional | optional | optional | optional | optional | optional | optional | optional | [reference/provider.md](../reference/provider.md) |
| `provider.status` | provider | required (publish) (2) | required (publish) (2) | required (publish) (2) | required (publish) (2) | required (publish) (2) | required (publish) (2) | required (publish) (2) | required (publish) (2) | [reference/provider.md](../reference/provider.md) |
| `provider.documents` | provider | optional | optional | optional | optional | optional | optional | optional | optional | [reference/documents.md](../reference/documents.md) |
| `provider.rate_limits` | provider | optional | optional | optional | optional | optional | optional | optional | optional | [reference/provider.md](../reference/provider.md) |
| `provider.time_created` | provider | required | required | required | required | required | required | required | required | [reference/provider.md](../reference/provider.md) |
| `provider.services_populator` | provider | optional | optional | optional | optional | optional | optional | optional | optional | [reference/provider.md](../reference/provider.md) |
| `provider.logo` | provider | optional | optional | optional | optional | optional | optional | optional | optional | [reference/documents.md](../reference/documents.md) |
| `provider.terms_of_service` | provider | optional | optional | optional | optional | optional | optional | optional | optional | [reference/documents.md](../reference/documents.md) |
| `offering.name` | offering | required | required | required | required | required | required | required | required | [reference/offering.md](../reference/offering.md) |
| `offering.display_name` | offering | optional | optional | optional | optional | optional | optional | optional | optional | [reference/offering.md](../reference/offering.md) |
| `offering.service_type` | offering | optional | optional | optional | optional | optional | optional | optional | optional | [reference/offering.md](../reference/offering.md) |
| `offering.capabilities` | offering | optional | optional | optional | optional | optional | optional | optional | optional | [reference/offering.md](../reference/offering.md) |
| `offering.summary` | offering | required | required | required | required | required | required | required | required | [reference/offering.md](../reference/offering.md) |
| `offering.description` | offering | required | required | required | required | required | required | required | required | [reference/offering.md](../reference/offering.md) |
| `offering.status` | offering | required (publish) (2) | required (publish) (2) | required (publish) (2) | required (publish) (2) | required (publish) (2) | required (publish) (2) | required (publish) (2) | required (publish) (2) | [reference/offering.md](../reference/offering.md) |
| `offering.details` | offering | required | optional | optional | optional | optional | optional | optional | optional | [reference/offering.md](../reference/offering.md) |
| `offering.payout_price` | offering | optional | optional | optional | optional | optional | optional | typical | typical | [reference/pricing.md](../reference/pricing.md) |
| `offering.upstream_access_config` | offering | not allowed (3) | required | required | required | required | required | required | required | [reference/channels.md](../reference/channels.md) |
| `offering.exports` | offering | optional | optional | optional | optional | optional | optional | optional | optional | [reference/exports.md](../reference/exports.md) |
| `offering.documents` | offering | optional | optional | optional | optional | optional (4) | optional | optional | optional | [reference/documents.md](../reference/documents.md) |
| `offering.currency` | offering | optional | optional | optional | optional | optional | optional | optional | optional | [reference/pricing.md](../reference/pricing.md) |
| `offering.tags` | offering | optional | optional | optional | optional | optional | optional | optional | optional | [reference/offering.md](../reference/offering.md) |
| `offering.time_created` | offering | required | required | required | required | required | required | required | required | [reference/offering.md](../reference/offering.md) |
| `offering.logo` | offering | optional | optional | optional | optional | optional | optional | optional | optional | [reference/documents.md](../reference/documents.md) |
| `offering.instance_spec` | offering | not allowed | not allowed | not allowed | not allowed | required (4) | not allowed | not allowed | not allowed | [reference/channels.md](../reference/channels.md) |
| `listing.name` | listing | required | required | required | required | required | required | required | required | [reference/listing.md](../reference/listing.md) |
| `listing.display_name` | listing | optional | optional | optional | optional | optional | optional | optional | optional | [reference/listing.md](../reference/listing.md) |
| `listing.status` | listing | required (publish) (2) | required (publish) (2) | required (publish) (2) | required (publish) (2) | required (publish) (2) | required (publish) (2) | required (publish) (2) | required (publish) (2) | [reference/listing.md](../reference/listing.md) |
| `listing.list_price` | listing | not allowed | optional | optional | optional | required (publish) | optional | typical | typical | [reference/pricing.md](../reference/pricing.md) |
| `listing.currency` | listing | optional | optional | optional | optional | optional | optional | optional | optional | [reference/pricing.md](../reference/pricing.md) |
| `listing.user_access_interfaces` | listing | not allowed | required (publish) | required (publish) | required (publish) | optional | not used (5) | not used (5) | not used (5) | [reference/interfaces.md](../reference/interfaces.md) |
| `listing.documents` | listing | optional | required (6) | required (6) | required (6) | required (publish) (6) | required (6) | required (6) | required (6) | [reference/documents.md](../reference/documents.md) |
| `listing.audience` | listing | optional | optional | optional | optional | optional | optional | optional | optional | [reference/listing.md](../reference/listing.md) |
| `listing.service_options` | listing | optional | optional | optional | optional | optional | optional | typical | typical | [reference/listing.md](../reference/listing.md) |
| `listing.time_created` | listing | required | required | required | required | required | required | required | required | [reference/listing.md](../reference/listing.md) |
| `channel.base_url` | offering | not allowed (3) | required | required | required | optional | not used (7) | not used (7) | not used (7) | [reference/channels.md](../reference/channels.md) |
| `channel.api_key` | offering | not allowed (3) | typical | typical (8) | typical | optional (9) | not used (10) | not used (10) | not used (10) | [reference/channels.md](../reference/channels.md) |
| `channel.params` | offering | not allowed (3) | optional | optional | required (11) | optional | optional | optional | optional | [reference/parameters.md](../reference/parameters.md) |
| `channel.customer_access_requests` | offering | not allowed (3) | optional | optional | optional | optional | required (publish) | required (publish) (12) | required (publish) (12) | [reference/exports.md](../reference/exports.md) |
| `channel.resources` | offering | not allowed | not allowed | not allowed | not allowed | required | not allowed | not allowed | not allowed | [reference/channels.md](../reference/channels.md) |

Notes:

1. The T5 column describes T5 with an access request. Without one the service has no channel and follows the T1 column.
2. Set it to `ready`. An omitted status is `draft`, which is refused.
3. T1 has no channel. Adding one makes it a channel service, which needs a connectivity test (and user_access_interfaces, for a channel the gateway reaches).
4. Or, instead of `instance_spec`, one `offering.documents` entry of category `instance_spec`; exactly one of the two.
5. Upload accepts it, but the service is then tested only through the gateway, where this channel has no upstream: an unscoped connectivity test runs in gateway mode, not platform mode, and one scoped to the channel with `meta.channels` leaves no runnable test. Whether submit passes depends on what the test script calls; leave interfaces out.
6. It must include a document of category `connectivity_test`; other documents alone (a getting_started guide, say) are refused.
7. Not used by T5 to T7, whose channel has no endpoint. With one, the gateway delivers the channel, so the listing also needs user_access_interfaces (the T2 shape).
8. In this variant `api_key` reads `customer_secrets`. Without it the channel sends no key, which the code allows.
9. Only together with `channel.base_url`: a server the gateway reaches.
10. Not used by T5 to T7. An `api_key` belongs to a server, so it needs a `base_url` and, with it, user_access_interfaces.
11. Required here only because the example's `base_url` reads `params.folder`; a channel that reads no parameter needs none.
12. T6 and T7 are the patterns that request `service:bill`; no rule checks that they do. `service:me` is optional (the T7 example has none).
