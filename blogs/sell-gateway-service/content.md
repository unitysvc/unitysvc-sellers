You run an API. Customers call it through the UnitySVC gateway with their own
UnitySVC key; the gateway meters each call, adds your key and forwards it.

![Customers call the gateway, which meters each call and calls your API.](flow.svg)

Example:
[`trash-pickup-api`](https://github.com/unitysvc-labs/unitysvc-services-trash-pickup/tree/main/services/specs/unitysvc-demo/trash-pickup-api),
which fronts a [small API](https://github.com/unitysvc-labs/unitysvc-services-trash-pickup/tree/main/apps/t2-api).

## Two addresses, two files

Keep these apart and the rest is detail.

```text
customer  ──  their UnitySVC key  ──>  gateway  ──  your key  ──>  your API
              user access interface              upstream access config
              (listing.json)                     (offering.json)
```

| | User access interface | Upstream access config |
|---|---|---|
| Question | Where do customers call? | Where does the gateway send it? |
| File | `listing.json`, `user_access_interfaces` | `offering.json`, `upstream_access_config` |
| Address | a gateway placeholder and a path, never your URL | your server's URL |
| Credential | none: customers use their UnitySVC key | your key, as a [secret](/blog/sell-secrets) |

## User access interface

```json
"user_access_interfaces": {
  "default": {
    "access_method": "http",
    "base_url": "${API_GATEWAY_BASE_URL}/demo/trash-pickup-days"
  }
}
```

- `base_url` starts with `${API_GATEWAY_BASE_URL}`, then a path you choose.
  `${API_GATEWAY_BASE_URL}/{{ service_name }}` uses the service name.
- On the platform this is `https://api.svcpass.com/demo/trash-pickup-days`.
- It is one address for everyone. It cannot hold your URL, a secret or anything
  about one customer. [Path rules](https://unitysvc-sellers.readthedocs.io/en/latest/reference/names/#gateway-paths).

## Upstream access config

```json
"upstream_access_config": {
  "default": {
    "access_method": "http",
    "base_url": "https://demo.unitysvc.dev/api/days",
    "api_key": "${ secrets.TRASH_API_KEY }"
  }
}
```

- `default` is the name of a **channel**: one way of delivering the service.
- `base_url` is your server. What the customer appends to the gateway address,
  such as `?zip=78701`, goes on to it.
- `api_key` names a secret of yours, never the value. The gateway removes the
  customer's UnitySVC key and sends yours.

## Price it

In the listing, what the customer pays per request:

```json
"list_price": {"type": "constant", "price": "0.001", "description": "$0.001 / request | demo"}
```

In the offering, what you receive:

```json
"payout_price": {"type": "revenue_share", "percentage": "80"}
```

For pricing by tokens, time or data, see [price types](https://unitysvc-sellers.readthedocs.io/en/latest/reference/pricing/#price-types).

## Test and publish

The listing needs a connectivity test. A ready-made one is enough:

```json
"documents": {"Connectivity test": {"$doc_preset": "api_connectivity"}}
```

```bash
export TRASH_API_KEY=your-upstream-key
usvc seller specs validate
usvc seller specs run-tests acme/trash-api          # calls your server directly
usvc seller secrets set TRASH_API_KEY               # store it on the platform
usvc seller specs upload acme/trash-api
usvc seller services run-tests acme/trash-api       # calls through the gateway
usvc seller services submit acme/trash-api
```

Use your own service and secret names. Once the service is `active`, a customer
calls:

```bash
curl -H "Authorization: Bearer $UNITYSVC_API_KEY" \
  "https://api.svcpass.com/demo/trash-pickup-days?zip=78701"
```

![What customers see: price and gateway address](page.png)

## Harder cases

| You need | Quick answer | Read |
|---|---|---|
| A setting per customer in the address | `params` on the channel, `{{ params.NAME }}` in `base_url` | [Parameters](/blog/sell-customer-parameters) |
| The customer's own provider key | `"api_key": "${ customer_secrets.NAME }"` | [Secrets](/blog/sell-secrets), [recipe](https://unitysvc-sellers.readthedocs.io/en/latest/recipes/metered-gateway/#customer-key) |
| The customer's own server | read `base_url` from `customer_secrets` too, and send no key of yours to it | [Recipe](https://unitysvc-sellers.readthedocs.io/en/latest/recipes/metered-gateway/#customer-endpoint) |
| No upstream key | leave `api_key` out | [Credentials](https://unitysvc-sellers.readthedocs.io/en/latest/reference/channels/#credentials) |
| AWS request signing | `"api_key": "__sigv4__"` with `access_key`, `secret_key`, `sigv4_service` | [Credentials](https://unitysvc-sellers.readthedocs.io/en/latest/reference/channels/#credentials) |
| Several models on one path | give each interface a `routing_key`, such as `{"model": "gpt-4"}` | [Routing keys](https://unitysvc-sellers.readthedocs.io/en/latest/reference/interfaces/#routing-keys) |
| Several ways to deliver one service | several channels, each priced if you like | [Channels](https://unitysvc-sellers.readthedocs.io/en/latest/reference/channels/), [prices per channel](https://unitysvc-sellers.readthedocs.io/en/latest/reference/pricing/#channel-based-pricing-channel) |
| Your upstream speaks another API format | `request_transformer` on the server | [HttpServer](https://unitysvc-sellers.readthedocs.io/en/latest/reference/channels/#httpserver) |
| Email, object storage or MCP | another `access_method` and gateway placeholder | [Channel models](https://unitysvc-sellers.readthedocs.io/en/latest/reference/channels/#access-method), [gateway rules](https://unitysvc-sellers.readthedocs.io/en/latest/reference/interfaces/#rules-by-gateway) |
| Your provider account has rate limits | `rate_limit_refs` on the channel | [Rate limits](https://unitysvc-sellers.readthedocs.io/en/latest/reference/provider/#provider-account-rate-limit-refs) |
| Hundreds of similar services | generate them from a template | [Write many services](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/many-services/) |

## More

- [Metered gateway recipe](https://unitysvc-sellers.readthedocs.io/en/latest/recipes/metered-gateway/): complete files.
- [Test a service](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/testing/) and [publish](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/publish/).
