Use this when customers sign up, use your product and pay you on your own site,
and you want UnitySVC to help them find it. It is the simplest service: three
files, no key, no test script. A [developer seller](/blog/sell-register) can publish
one too.

![A customer finds your listing on UnitySVC, then uses and pays on your site.](flow.svg)

Example:
[`trash-pickup-web`](https://github.com/unitysvc-labs/unitysvc-services-trash-pickup/tree/main/services/specs/unitysvc-demo/trash-pickup-web),
which lists a [website](https://github.com/unitysvc-labs/unitysvc-services-trash-pickup/tree/main/apps/t1-website).

## The key requirements

| Do | Do not |
|---|---|
| give `details.links.homepage` in the offering | declare `upstream_access_config` (no channels) |
| use `https://` links, at most 10 | add `user_access_interfaces` to the listing |
| say in the description what it costs on your site and how to start | add a `list_price` |

## The files

`offering.json` says what the product is and where it lives:

```json
{
  "name": "trash-pickup-web",
  "summary": "T1 example: a trash pickup lookup website, listed on UnitySVC.",
  "description": "A website that shows the next trash and recycling days for a zip code. ...",
  "details": {
    "links": {
      "homepage": "https://demo.unitysvc.dev/trash-pickup-days",
      "Documentation": "https://github.com/unitysvc-labs/unitysvc-services-trash-pickup"
    }
  },
  "status": "ready"
}
```

`listing.json` says how it appears in the catalog:

```json
{
  "name": "unitysvc-demo/trash-pickup-web",
  "display_name": "Trash Pickup Days: Website (T1 demo)",
  "audience": ["Anyone who wants to try the website; no account needed"],
  "status": "ready"
}
```

`provider.json` says who publishes it. All three need `"status": "ready"`.

The folder path is the service name: these files are in
`specs/unitysvc-demo/trash-pickup-web/`, and `unitysvc-demo` is the provider's
`name`.

![The demo listing on unitysvc.com, with its link to the seller site](page.png)

## Publish it

```bash
usvc seller specs validate
usvc seller specs run-tests acme/notes-app
usvc seller specs upload acme/notes-app --submit
usvc seller services set-visibility public acme/notes-app
```

Replace `acme/notes-app` with your service name. `run-tests` checks that each
link answers, and the platform checks them again after you submit. Set the
visibility once the service is `active`.

If you copy the demo folder, delete its `service.json`: it holds the demo's
service id ([why](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/publish/#servicejson)).

## More

- [External listing recipe](https://unitysvc-sellers.readthedocs.io/en/latest/recipes/external-listing/), in TOML or JSON.
- To add an API to the same product, see [gateway service](/blog/sell-gateway-service).
