# Service models: readiness and open questions

Moved from the retired seller page *Choose a Service Model* (§6 and §7), which
was written before the T4–T7 contracts shipped. It has not been checked against
the code and is kept as a design note only; the seller pages are the recipes
under `docs/recipes/`.

## What each type needs from the platform today

| Type | Ready now | Depends on |
| --- | --- | --- |
| T2 Metered gateway, T3 Per-customer gateway | Yes | — |
| T0 Open-source app | Hand-made keys with grants; the Me surfaces (`/ai`, `/notify`, `/email`, `/me`, `/log`, `/storage`) | Connect issuing the key to the customer; policy templates; "Link to" when the author starts selling |
| T1 Ads only | `external` channels per the live docs; daily probe | Confirm the declaration fields in the core release that carries `external` |
| T5, T6, T7 (`/bill`, `me_bound`) | `bill` service and `customer_access_requests` exist; grant limits are being enforced | Limit enforcement ([unitysvc#2731](https://github.com/unitysvc/unitysvc/issues/2731)); `invoke` for "Try now" (the invoke design); `/storage` grants (the storage design, deferred); a Me connectivity preset |
| T4 Hosted app | Prototype runner and staging cluster | Core contract [unitysvc#2999](https://github.com/unitysvc/unitysvc/issues/2999), spec [#3000](https://github.com/unitysvc/unitysvc/issues/3000), lifecycle and billing [#3001](https://github.com/unitysvc/unitysvc/issues/3001), customer release gates [#3007](https://github.com/unitysvc/unitysvc/issues/3007) |

## Open questions for the guide

1. **Metered price plus `/bill` on one listing.** A multi-tenant API that also charges per run (T3 + T5) needs either two prices on one listing or two services. Decide the rule before the guide promises either.
2. **External channel declaration.** This draft uses `"type": "external"` with `url` and `description`; confirm the field names once the core release that carries `external` and `me_bound` is published.
3. **Container channel fields** (`access_method: "container"`, `resources`, `entries`, `spec`, the `container_spec` document category): placeholders until [unitysvc#2999](https://github.com/unitysvc/unitysvc/issues/2999) / [#3000](https://github.com/unitysvc/unitysvc/issues/3000) fix the names.
4. **Seller-run instances.** A private container listing (`visibility: "private"` is a placeholder), an entry authenticated by the seller rather than a customer key, and a `{{ instances.<name>.entries.<entry> }}` upstream reference are all proposed in §5.4.1 and exist nowhere yet. The alternative is pasting the instance URL into `base_url`.
5. **Keys issued to the customer (T0).** `key_holder: "customer"` on a Me channel, the listing's Connect flow and the "Link to" upgrade are proposed; the hand-made key with a pasted policy template is the path that exists in design today.
6. **A test for Me-bound services.** T5 to T7 have no gateway call to probe. Decide what the daily test is: a `me_connectivity` preset that leases a key and lists its grants, or no test and a manual review.
7. **Labs as seller.** Which provider open-source listings live under (`labs/…` as OpenLine does), and whether authors can be credited on the listing without being paid.
8. **Consent for paid third-party hosting.** §5.4.2 proposes license plus notification, labelling, author precedence and disputes, with no consent requirement beyond the license. Decide whether that is enough, and whether `license` and `source` become required fields for every container offering.
9. **Provider = author and service names.** Service names are `provider/service`, so two sellers hosting the same project would both want `open-webui/open-webui`. Decide whether names are unique per seller (and the catalog shows the seller), or whether hosted listings take a seller-qualified name such as `open-webui/open-webui@acme`. The catalog also needs to show provider and seller separately, with "by the author" when they coincide.
