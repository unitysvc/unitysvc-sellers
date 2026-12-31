Your app ships as a container. UnitySVC runs a private copy for each customer
who enrolls, so you operate no server, and bills the time it runs.

![UnitySVC runs a private container for each customer and bills its running time.](flow.svg)

Example:
[`trash-pickup-box`](https://github.com/unitysvc-labs/unitysvc-services-trash-pickup/tree/main/services/specs/unitysvc-demo/trash-pickup-box),
a reminder built from
[`apps/t4-container`](https://github.com/unitysvc-labs/unitysvc-services-trash-pickup/tree/main/apps/t4-container).

## 1. Publish an image

Build your app into an image in a registry the platform can pull from, such as
a public GitHub container registry package.

## 2. Describe it in `compose.yaml`

```yaml
services:
  reminder:
    image: ghcr.io/unitysvc-labs/trash-pickup-t4:0.1.2@sha256:2397f14ca10d29af09b51d525a9347dded3b6cecfb252e93c45e163597747234
    ports:
      - 8000
    volumes:
      - data:/data
volumes:
  data:
```

Pin the digest, so customers run exactly what you tested. Only named volumes can
be mounted.

## 3. Declare a container channel

In `offering.json`, with `"instance_spec": "compose.yaml"`:

```json
"upstream_access_config": {
  "default": {
    "access_method": "container",
    "resources": "nano",
    "entries": [{"name": "web", "service": "reminder", "port": 8000, "auth": "login"}],
    "environment": {
      "reminder": {
        "ZIP_CODE": "{{ params.zip }}",
        "UNITYSVC_API_KEY": "{{ enrollment.apikey }}"
      }
    }
  }
}
```

| Key | Meaning |
|---|---|
| `resources` | the size each copy runs on; see [container sizes](https://unitysvc.com/docs?topic=container-sizes) |
| `entries` | the addresses a customer opens |
| `environment` | only `{{ params.NAME }}` and `{{ enrollment.apikey }}` are filled in |

The full demo also declares the `zip` [parameter](/blog/sell-customer-parameters), asks the
customer for access to notifications and storage
(`customer_access_requests`), and persists `/data` so a restart does not alert
twice. A volume you do not persist is
[lost when the instance is replaced](https://unitysvc-sellers.readthedocs.io/en/latest/reference/channels/#persistent-storage).

## 4. Set the price

`base_cost` is what the platform pays to run your size. Price around it:

```json
"list_price": {
  "type": "multiply",
  "factor": "1.2",
  "base": {"type": "base_cost"},
  "description": "$3.60 / month | if run nonstop; billed by the minute while running (demo)"
}
```

```json
"payout_price": {"type": "revenue_share", "percentage": "80"}
```

- `factor` is your margin: `1.2` is cost plus 20%. Your payout is calculated
  after the platform's cost is taken out.
- A bare `{"type": "base_cost"}` charges the cost only, so you earn nothing.
  A [developer seller](/blog/sell-register) must price this way.
- A price below the cost is refused.

![What customers see: price, size, volumes and requested access](page.png)

## 5. Test and publish

```json
"documents": {"Connectivity test": {"$doc_preset": "container_connectivity"}}
```

```bash
usvc seller specs validate
usvc seller specs run-tests acme/reminder       # needs Docker
usvc seller specs upload acme/reminder
usvc seller services run-tests acme/reminder    # starts an instance on the platform
usvc seller services submit acme/reminder
```

Remember: a container channel cannot share a service with other channels. To
offer a hosted copy and an API, publish two services.

Once the service is live, changing `compose.yaml` goes through testing and
review again.

## More

- [Hosted app recipe](https://unitysvc-sellers.readthedocs.io/en/latest/recipes/hosted-app/).
- [Container channels](https://unitysvc-sellers.readthedocs.io/en/latest/reference/channels/#container-channels) and
  [`base_cost`](https://unitysvc-sellers.readthedocs.io/en/latest/reference/pricing/#basecostpricedata).
