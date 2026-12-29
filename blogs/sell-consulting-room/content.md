You do the work: advice, review, tutoring. Each customer gets a private
[room](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/rooms/) with you, and you charge per answer, hour or
deliverable from their UnitySVC wallet.

![A customer asks in a private room, you answer, and the answer is billed.](flow.svg)

> **Note:** Only [trusted or partner sellers](/blog/sell-register) can publish this today,
> because it needs a test script of your own.

Example:
[`trash-pickup-help`](https://github.com/unitysvc-labs/unitysvc-services-trash-pickup/tree/main/services/specs/unitysvc-demo/trash-pickup-help).
A program answers in the demo
([`apps/t7-help`](https://github.com/unitysvc-labs/unitysvc-services-trash-pickup/tree/main/apps/t7-help));
a person can do the same job from a terminal.

## Ask for a room and permission to charge

There is no server for the gateway to call. The channel only says what the
customer approves when enrolling:

```json
"upstream_access_config": {
  "default": {
    "customer_access_requests": [
      {
        "object": "resource:room",
        "options": "kind=support",
        "permissions": ["join", "read", "post"],
        "required": true,
        "justification": "A private room where you ask and the automated reply answers."
      },
      {
        "object": "service:bill",
        "options": "max_units_per_charge=1",
        "permissions": ["charge"],
        "required": true,
        "justification": "Charges $0.01 for each answered question, one at a time."
      }
    ]
  }
}
```

The customer reads each `justification` before approving. Say plainly what it
costs.

![What customers approve before enrolling](page.png)

## Price one unit

```json
"list_price": {"type": "step", "price": "0.01", "description": "$0.01 / answer | real charge (demo)"}
```

A charge of N units costs N times `price`. Nothing measures hours: for
consulting by the hour, one unit is one hour, and you say how many you worked.
If you charge several hours at once, raise `max_units_per_charge`.

In the offering, set `payout_price` to your share. In the listing,
`"service_options": {"enrollment": {"limit_per_customer": 1}}` gives each
customer one engagement and one room.

## Test script

The listing needs a connectivity test that shows you are reachable. The demo's
checks that the responder's health page answers:

```json
"documents": {
  "Connectivity test": {"category": "connectivity_test", "mime_type": "python", "file_path": "connectivity.py"}
}
```

```bash
usvc seller specs validate
usvc seller specs run-tests acme/consulting
usvc seller specs upload acme/consulting
usvc seller services run-tests acme/consulting
usvc seller services submit acme/consulting
```

## Do the work

Answer from your terminal:

```bash
pip install "unitysvc-sellers[chat]"
usvc seller rooms chat --enrollment <enrollment-id>
```

Then charge in the same room, with no code:

```text
!charge 2 Dataset review, two hours
```

[`!charge`](/blog/sell-bill-customers) is for a person. A program
that answers, like the demo's
[`responder.py`](https://github.com/unitysvc-labs/unitysvc-services-trash-pickup/blob/main/apps/t7-help/responder.py),
charges [through `bill`](/blog/sell-bill-customers) instead. A
charge the customer cannot pay, or over their limit, is refused.

## More

- [Human services recipe](https://unitysvc-sellers.readthedocs.io/en/latest/recipes/human-services/).
- [Rooms](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/rooms/) and
  [access requests](https://unitysvc-sellers.readthedocs.io/en/latest/reference/exports/#customer-access-requests).
