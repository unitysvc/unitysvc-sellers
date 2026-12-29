Customers pay from their UnitySVC [wallet](https://unitysvc.com/docs?audience=seller&topic=wallet),
and you handle no cards. You set two prices, then pick how a charge is made.

![The customer pays the list price and you receive the payout price.](prices.svg)

## Two prices

| Price | File | Answers |
|---|---|---|
| `list_price` | `listing.json` | what does the customer pay for one unit? |
| `payout_price` | `offering.json` | what do you receive? |

```json
"list_price": {"type": "step", "price": "0.01", "description": "$0.01 / alert"}
```

```json
"payout_price": {"type": "revenue_share", "percentage": "80"}
```

With these, ten alerts cost the customer $0.10 and pay you $0.08.

- `revenue_share` is your percentage of what the customer is charged. It is the
  simple choice; a `payout_price` may also be a price of its own.
- **Always set `payout_price`.**
- A seller-funded [promotion](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/catalog-extras/) lowers the amount your
  share is taken from.
- Write amounts as strings (`"0.01"`), and say the unit in `description`: it is
  what the customer reads.

Earnings are invoiced monthly and then released for
[payout](https://unitysvc.com/docs?audience=seller&topic=invoices-payouts).

## Four ways to make a charge

| Your service | Who triggers the charge | A unit is | `list_price` type |
|---|---|---|---|
| [Gateway service](/blog/sell-gateway-service) | the gateway, automatically | a call, tokens, time or bytes | `constant`, token, time, data, ... |
| [Hosted app](/blog/sell-hosted-app) | the platform, automatically | running time | `base_cost`, usually with a margin |
| [Your own app](/blog/sell-app-that-charges) | your software, through `bill` | whatever you define | `step` |
| [Consulting](/blog/sell-consulting-room) | you, with `!charge` in the room | whatever you define | `step` |

## Gateway: nothing to write

The gateway measures each call and applies the listing price. Choose the type
that matches how usage is measured:

```json
"list_price": {"type": "constant", "price": "0.001", "description": "$0.001 / request"}
```

```json
"list_price": {"type": "one_million_tokens", "input": "0.50", "output": "1.50"}
```

[All price types](https://unitysvc-sellers.readthedocs.io/en/latest/reference/pricing/#price-types).

## Asking permission to charge

The last two ways charge for work the platform cannot see, so the customer must
approve it when enrolling. Request `service:bill` on the channel:

```json
"customer_access_requests": [
  {"object": "service:bill", "permissions": ["charge"], "options": "max_units_per_charge=1",
   "required": true, "justification": "Charges $0.01 for each alert sent, one at a time."}
]
```

`max_units_per_charge` bounds one charge. Ask for as little as you need, and say
the cost in `justification`. A charge beyond what was approved is refused.

Services that request this need a test script of their own, so only
[trusted or partner sellers](/blog/sell-register) can publish them.

## `bill`: charge from your software

Lease a key for the enrollment, then send the number of units. The key is the
enrollment's, so the charge cannot reach anyone else:

```python
from unitysvc import Client as CustomerClient
from unitysvc_sellers import Client as SellerClient

seller = SellerClient.from_env()

with seller.enrollments.lease_key(enrollment_id) as lease:
    with CustomerClient(api_key=lease.apikey) as customer:
        response = customer.dispatch(
            "bill",
            json={"units": 1, "description": "Trash pickup alert for 2027-01-05"},
            headers={"Idempotency-Key": f"{enrollment_id}-2027-01-05"},
        )
        response.raise_for_status()
```

The same call over HTTP is `POST https://api.svcpass.com/bill` with that key.

- **`Idempotency-Key` is required.** Build it from what you delivered, so a
  retry, including one after a `503`, cannot charge twice.
- **`202` means received, not billed.** The charge is decided shortly after and
  can still be refused, for example over a spending limit. `GET /bill` with the
  `query` permission lists the outcomes.
- **Refund** with `POST /bill/refund` and `{"charge_id": ...}`, which needs the
  `refund` permission.
- **Deliver first, then charge**, so nobody pays for something not sent.

Full worker:
[`alerts.py`](https://github.com/unitysvc-labs/unitysvc-services-trash-pickup/blob/main/apps/t6-paid-alerts/alerts.py).

## `!charge`: charge from the room

For work you do by hand, type a command in the customer's support room, in the
web app or from your terminal. No code is needed:

```text
!charge 3 Dataset review, three hours
```

```bash
usvc seller rooms chat --enrollment <enrollment-id>
```

| Command | Does |
|---|---|
| `!charge [e/CODE] UNITS [DESCRIPTION]` | charges UNITS × `list_price`; name the enrollment (`e/CODE`) if the customer has several |
| `!charges [N]` | lists recent charges |
| `!refund CHARGE_ID [REASON]` | returns what remains of a charge |

- The customer sees the command's result in the room. It first says the charge is
  pending, then the room is told whether it was billed or refused.
- You need to be the account's owner or a billing manager. With an API key, the
  key needs write access to enrollments (`api:enrollments`).
- If an outcome is unknown, check `!charges` before sending it again.
- Cancelling an enrollment ends the customer's approval, so charge before then.

## Which of `bill` and `!charge`?

Use `bill` when software knows that a unit was delivered, and `!charge` when a
person decides. Both use the same permission and price, so one service can use
either.

## More

- [Pricing reference](https://unitysvc-sellers.readthedocs.io/en/latest/reference/pricing/).
- [Service billing](https://unitysvc.com/docs?audience=seller&topic=service-billing).
