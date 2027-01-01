# UnitySVC Seller SDK

`unitysvc-sellers` is how a seller puts services on the
[UnitySVC](https://unitysvc.com) platform and runs them there. You describe each
service in files kept in git, check them on your machine, and upload them; the
platform then handles enrollment, gateway routing, metering, billing and
payouts.

The package has two front ends over the same seller API:

- **The `usvc seller` command.** `usvc seller specs …` works on the files in your
  repository; `usvc seller services | promotions | groups | secrets | templates |
  rooms …` work on what is already on the platform.
- **The Python SDK**, `unitysvc_sellers.Client` and `AsyncClient`, for scripts
  and CI ([SDK guide](sdk/guide.md)).

```bash
pip install unitysvc-sellers
export UNITYSVC_SELLER_API_KEY="svcpass_..."
```

## Three ways in

- **Learning by example?** Short walkthroughs with pictures are on the
  [UnitySVC blog](https://unitysvc.com/blog). These pages are the reference.
- **New here?** The [quick start](quickstart.md) takes you from an empty folder
  to a submitted service.
- **Which kind of service are you selling?** [Service models](choose/service-models.md)
  matches your service to a recipe with a complete, validated example.
- **Know what you want to do?** The task pages:
  [set up a repository](tasks/repository.md),
  [write many services](tasks/many-services.md),
  [manage secrets](tasks/secrets.md),
  [add documents](tasks/documents.md),
  [test](tasks/testing.md),
  [publish](tasks/publish.md),
  [operate](tasks/operate.md),
  [promotions and groups](tasks/catalog-extras.md),
  [rooms](tasks/rooms.md).

Every field of every file is in the reference, starting with the
[listing](reference/listing.md); every command is in the
[CLI reference](reference/cli.md). To have Claude Code write services by these
rules, install the [Claude Code skill](reference/claude-code-skill.md).

## Support

- [GitHub](https://github.com/unitysvc/unitysvc-sellers) and
  [issues](https://github.com/unitysvc/unitysvc-sellers/issues)
- [PyPI](https://pypi.org/project/unitysvc-sellers/)

Licensed under the MIT License.
