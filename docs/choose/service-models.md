# Choose a service model

Start with how the customer uses your service. T1 to T7 are typical ways of using the platform's
features, not types a spec declares, so a service can combine them differently. How each one works,
including billing and payouts, is described on unitysvc.com; the [element map](element-map.md) lists
what each needs in its spec files. To add capacity to a pooled service instead, see
[Join a pooled service](../recipes/platform-member.md). To start from a template instead of a
folder, see [service model templates](../tasks/many-services.md#service-model-templates).

## T1: Ads only

![A customer finds your listing in the UnitySVC catalog, then uses and pays for the service on your own site.](https://unitysvc.com/docs/service-models/t1-ads-only.svg)

Write this if you only want to be found: the listing links to your site, where customers sign up, use the service and pay you.

[How it works](https://unitysvc.com/docs?audience=seller&topic=seller) · [Write the spec](../recipes/external-listing.md)

## T2: Metered gateway

![Two customers call the gateway with their own UnitySVC keys, and the gateway calls one upstream API with the seller's key.](https://unitysvc.com/docs/service-models/t2-metered-gateway.svg)

Write this if customers call an API through the gateway, which reaches your upstream with your own key.

[How it works](https://unitysvc.com/docs?audience=seller&topic=seller) · [Write the spec](../recipes/metered-gateway.md)

### T2 with the customer's key (BYOK)

![A customer calls the gateway with a UnitySVC key, and the gateway calls a provider API with that customer's own provider key.](https://unitysvc.com/docs/service-models/t2-byok.svg)

Write this if the gateway should call a provider's API with a key each customer stores as their own secret.

[How it works](https://unitysvc.com/docs?audience=seller&topic=seller) · [Write the spec](../recipes/metered-gateway.md#customer-key)

### T2 with the customer's endpoint (BYOE)

![A customer calls the gateway with a UnitySVC key, and the gateway forwards to a server the customer runs, with the customer's credential.](https://unitysvc.com/docs/service-models/t2-byoe.svg)

Write this if each customer runs the server and stores its address, and any key it needs, as their own secrets.

[How it works](https://unitysvc.com/docs?audience=seller&topic=seller) · [Write the spec](../recipes/metered-gateway.md#customer-endpoint)

## T3: Per-customer gateway

![Two customers each have an enrollment with their own settings, and the gateway sends each one's messages to their own destination.](https://unitysvc.com/docs/service-models/t3-per-customer-gateway.svg)

Write this if each customer enrolls with their own settings, such as a folder or a webhook, which decide where the gateway sends their calls.

[How it works](https://unitysvc.com/docs?audience=seller&topic=seller) · [Write the spec](../recipes/per-customer-gateway.md)

## T4: Hosted app

![You supply a container, UnitySVC runs a private instance of it, and the customer opens its own URL.](https://unitysvc.com/docs/service-models/t4-hosted-app.svg)

Write this if your app ships as containers (a Compose file) and UnitySVC should run a private copy for each customer who enrolls.

[How it works](https://unitysvc.com/docs?audience=seller&topic=seller) · [Write the spec](../recipes/hosted-app.md)

## T5: App using Me services

![A customer uses your app on your server or their own device, and may connect it to their UnitySVC AI, files and notifications.](https://unitysvc.com/docs/service-models/t5-off-gateway-app.svg)

Write this if your app runs outside UnitySVC, charges nothing through it, and may ask to use a customer's Me services (only trusted or partner sellers can publish one that asks).

[How it works](https://unitysvc.com/docs?audience=seller&topic=seller) · [Write the spec](../recipes/me-services-app.md)

## T6: Billed app

![A customer uses your app directly, enrolls on UnitySVC, and approves charges that the app sends to UnitySVC billing.](https://unitysvc.com/docs/service-models/t6-own-app-billed-here.svg)

Write this if your app runs outside UnitySVC and charges customers per report, job or other unit through UnitySVC (only trusted or partner sellers can publish this).

[How it works](https://unitysvc.com/docs?audience=seller&topic=seller) · [Write the spec](../recipes/billed-app.md)

## T7: Human services

![A customer and a professional talk in a shared room and exchange notes and deliverables.](https://unitysvc.com/docs/service-models/t7-human-services.svg)

Write this if you do the work yourself, meet the customer in a private room, and charge per hour or deliverable (only trusted or partner sellers can publish this).

[How it works](https://unitysvc.com/docs?audience=seller&topic=seller) · [Write the spec](../recipes/human-services.md)
