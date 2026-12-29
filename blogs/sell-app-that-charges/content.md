Your software runs on your server or the customer's device, not behind the
gateway. Customers enroll, approve what it may do, and it can notify them, use
their files or AI, and charge them.

![Your app sends an alert, then charges the customer wallet for it.](flow.svg)

> **Note:** A service that asks for this access needs a test script of your own, so only
> [trusted or partner sellers](/blog/sell-register) can publish it today.

Examples:
[`trash-pickup-alerts`](https://github.com/unitysvc-labs/unitysvc-services-trash-pickup/tree/main/services/specs/unitysvc-demo/trash-pickup-alerts)
is free;
[`trash-pickup-alerts-paid`](https://github.com/unitysvc-labs/unitysvc-services-trash-pickup/tree/main/services/specs/unitysvc-demo/trash-pickup-alerts-paid)
charges a cent per alert.

## From free to paid

The free app asks only to notify:

```json
{"object": "service:notify", "permissions": ["invoke"], "required": true,
 "justification": "Sends you the alert the day before pickup."}
```

The paid one adds a request to charge:

```json
{"object": "service:bill", "permissions": ["charge"], "options": "max_units_per_charge=1",
 "required": true, "justification": "Charges $0.01 for each alert sent, one at a time."}
```

and a price per unit in the listing, with a `payout_price` in the offering:

```json
"list_price": {"type": "step", "price": "0.01", "description": "$0.01 / alert | real charge (demo)"}
```

Both requests go in the channel's `customer_access_requests`. The channel has no
`base_url`, and the listing has no `user_access_interfaces`.

![What customers approve before enrolling](page.png)

## Charge after delivering

Your worker lists active enrollments, leases a key for one, does the work, then
charges with that key. See [charging with `bill`](/blog/sell-bill-customers)
for the call, and
[`alerts.py`](https://github.com/unitysvc-labs/unitysvc-services-trash-pickup/blob/main/apps/t6-paid-alerts/alerts.py)
for the whole worker.

## More

- [Me services app recipe](https://unitysvc-sellers.readthedocs.io/en/latest/recipes/me-services-app/) and
  [billed app recipe](https://unitysvc-sellers.readthedocs.io/en/latest/recipes/billed-app/).
- [Service billing](https://unitysvc.com/docs?audience=seller&topic=service-billing).
