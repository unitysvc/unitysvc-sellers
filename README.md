# unitysvc-sellers

The seller toolkit for [UnitySVC](https://unitysvc.com/): the `usvc seller`
command and the `unitysvc_sellers` Python SDK. Describe your services in files
kept in git, check them on your machine, upload them to the platform, and run
them there.

## Install

```bash
pip install unitysvc-sellers
```

Python 3.11 or later. The package depends on
[`unitysvc-core`](https://pypi.org/project/unitysvc-core/), which holds the file
schemas. Specs written for `unitysvc-core` releases before 0.3.0 need
[migrating](https://unitysvc-sellers.readthedocs.io/en/latest/reference/migrating-core-030/).

## Example

With a service folder under `specs/` (the
[quick start](https://unitysvc-sellers.readthedocs.io/en/latest/quickstart/)
writes one):

```bash
export UNITYSVC_SELLER_API_KEY="svcpass_..."
usvc seller specs validate
usvc seller specs upload --submit
usvc seller services list
```

The same operations from Python:

```python
from unitysvc_sellers import Client

with Client() as client:  # reads UNITYSVC_SELLER_API_KEY
    for svc in client.services.list(status="active"):
        print(svc.id, svc.name, svc.status)
```

## Documentation

| | |
|---|---|
| Start | [Quick start](https://unitysvc-sellers.readthedocs.io/en/latest/quickstart/) · [Service models](https://unitysvc-sellers.readthedocs.io/en/latest/choose/service-models/) |
| Tasks | [Set up a repository](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/repository/) · [Write many services](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/many-services/) · [Publish](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/publish/) · [Operate](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/operate/) |
| Reference | [CLI](https://unitysvc-sellers.readthedocs.io/en/latest/reference/cli/) · [Listing](https://unitysvc-sellers.readthedocs.io/en/latest/reference/listing/) · [Offering](https://unitysvc-sellers.readthedocs.io/en/latest/reference/offering/) · [Provider](https://unitysvc-sellers.readthedocs.io/en/latest/reference/provider/) |
| SDK | [SDK guide](https://unitysvc-sellers.readthedocs.io/en/latest/sdk/guide/) · [SDK reference](https://unitysvc-sellers.readthedocs.io/en/latest/sdk/reference/) |
| Seller API | [Swagger UI](https://seller.unitysvc.com/docs) · [ReDoc](https://seller.unitysvc.com/redoc) |

This repository also ships a [Claude Code](https://claude.com/claude-code) skill,
`skills/writing-unitysvc-services/SKILL.md`, that teaches Claude to write
services by these rules:
[Claude Code skill](https://unitysvc-sellers.readthedocs.io/en/latest/reference/claude-code-skill/).

## License

MIT
