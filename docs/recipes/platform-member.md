# Join a platform service

For a seller who adds their own capacity to a platform service: customers call
the platform service at its `/p` address, and it routes each request to one of
its members. [How it works](https://unitysvc.com/docs?audience=seller&topic=platform-service)

## Platform features

A member is a private service of yours, created by the platform from the
platform service's system template with your parameters: your upstream, your
secret, your prices. You write one parameter file, not a spec. That is a typical
use of the platform's features, not a type a spec declares.

## Files

```text
member-services/llm-premium/acme/
├── chat-model.json            the parameter file
└── chat-model.service.json    written by the first upload; commit it
templates/                     must exist, even empty
specs/                         your other services
```

The member's service name is the parameter file's path under
`member-services/`: here `llm-premium/acme/chat-model`, which is the platform
service, the provider and the member's name. The older directory name
`platform_services/` is still read.

## The parameter file

Parameter files are JSON only: a `.toml` parameter file is ignored.

```json
--8<-- "docs/examples/platform-member/member-services/llm-premium/acme/chat-model.json"
```

- `template` names the platform service's system template.
- `parameters.service_name` must equal the path under `member-services/`.
- The other parameters are the template's own. In this example `price_*` is
  the member's list price, what the platform pays for your capacity, and
  `payout_*` its payout price.

`usvc seller specs validate` checks only those two fields and the shape of the
file. It does not check that the template exists or that your parameters fit
it, so read the template first:

```bash
usvc seller templates list
usvc seller templates show llm-premium
```

## What to change

- The path and `service_name`: the platform service, your provider, your
  member's name.
- `template`: the template `templates show` describes.
- `parameters`: the ones the template asks for, with your values. If one names
  a secret of yours, store that secret before you upload.

## How to test

```bash
usvc seller secrets set ACME_API_KEY
usvc seller specs validate
usvc seller specs expand member-services/llm-premium/acme/chat-model
usvc seller specs upload member-services/llm-premium/acme/chat-model --submit
```

`specs expand` asks the platform to render the template with your parameters
and writes the result under `expanded/`, without creating a service. Upload
writes `chat-model.service.json` with the member's service id; commit it. The
next upload updates the service of the same name, and the id chooses between
services of that name ([service.json](../tasks/publish.md#servicejson)). `usvc seller services show` names the
platform service a member backs, and `--local-ids` commands such as
`usvc seller services submit --local-ids` read the sidecars too, taking the
provider from the segment after the platform service.

`--submit` sends the member for review as it uploads: it is `pending` while
the platform runs its tests, then `review` (awaiting approval) or `active`, or
`rejected`.

## Keeping members current

A script that writes your parameter files with `write_params_from_iterator`
(`unitysvc_sellers.params_render`) also updates members. A member mirrors the
regular service at the same path under `specs/`: `member-services/llm-premium/acme/chat-model.json`
mirrors `specs/acme/chat-model`.

- When the regular service is written, the member's `price_*` and `payout_*`
  parameters that it already has are copied from the regular service's
  `list_price` and `payout_price`, and its `status` parameter is removed.
- When it is not, and the script deprecates missing services, the member gets
  `"status": "deprecated"` among its parameters.

The refresh rewrites the parameter file itself. A price you set on purpose goes
in `chat-model.override.json` beside it, with the same shape
(`{"parameters": {...}}`): every command merges it over the parameter file, and
the refresh leaves it alone.

## Links

- [Publish platform services](../tasks/publish-platform-services.md): for
  sellers who publish the platform service itself.
- [Names](../reference/names.md#cli-selection): selecting services on the CLI.
