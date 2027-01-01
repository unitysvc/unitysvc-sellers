Short walkthroughs, one topic each. They build on one small example, an app
that tells residents their trash pickup days, published seven ways in
[unitysvc-services-trash-pickup](https://github.com/unitysvc-labs/unitysvc-services-trash-pickup).
The schedule it serves is fictional demo data.
For the whole picture first, read [Seven ways to bring your app to customers on
UnitySVC](/blog/seven-ways-trash-pickup-days).

![Customers have one prepaid wallet for every seller, so a one-cent charge works.](overview.svg)

A tutorial shows the basic path. The [recipes](https://unitysvc-sellers.readthedocs.io/en/latest/choose/service-models/)
hold complete validated examples, and the reference pages define every field.

| Tutorial | You will | Example |
|---|---|---|
| [1. Register as a seller](/blog/sell-register) | apply to sell, register as a developer or start earning later | |
| [2. List a product (ads only)](/blog/sell-list-a-product) | publish a listing that links to your site (T1) | `trash-pickup-web` |
| [3. Publish a gateway service](/blog/sell-gateway-service) | put your API behind the gateway (T2) | `trash-pickup-api` |
| [4. Ask customers for parameters](/blog/sell-customer-parameters) | require a setting at enrollment (T3) | `trash-pickup-mine` |
| [5. Use secrets](/blog/sell-secrets) | keep keys out of your spec files | `seller.secrets.txt` |
| [6. Deploy a hosted app](/blog/sell-hosted-app) | run a container per customer and price it (T4) | `trash-pickup-box` |
| [7. Sell consulting in a room](/blog/sell-consulting-room) | meet customers in a private room and charge them (T7) | `trash-pickup-help` |
| [8. Bill customers](/blog/sell-bill-customers) | set prices, and charge by gateway, `bill` or `!charge` | |
| [9. Build an app that charges](/blog/sell-app-that-charges) | run software yourself and bill from it (T5, T6) | `trash-pickup-alerts-paid` |

Start with tutorial 1, then [install the package and set your
key](https://unitysvc-sellers.readthedocs.io/en/latest/quickstart/#1-install). Every other tutorial assumes both.
