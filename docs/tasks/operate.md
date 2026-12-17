# Operate live services

Once a service is uploaded, manage it with `usvc seller services`. Every
command here needs your API key
([`UNITYSVC_SELLER_API_KEY`](https://unitysvc.com/docs?audience=seller&topic=api-key)).
What each status means, and how a service moves between them:
[service](https://unitysvc.com/docs?audience=seller&topic=service).

## Inspect

```bash
usvc seller services list
usvc seller services list --status active --visibility public
usvc seller services list --local-ids
usvc seller services show acme/chat-api
usvc seller services show acme/chat-api --format json
```

`list` shows 50 services a page (`--all` shows every page); `--local-ids` shows
only the services whose ids are recorded in `service.json` files under the
current folder. `show` needs a name that matches one service; while an active
service has a revision, the name matches both, so pass `--id` with the id
`list` shows.

## Choose the services a command acts on

The commands that change status take exactly one of:

| Selector | Acts on |
|---|---|
| `acme/chat-api`, `'acme/*'` | services whose name matches, of those in a status the command accepts |
| `--id 6c55d6d9` | that one service, whatever its status (an id prefix of 8 characters or more) |
| `--all` | every service of yours in a status the command accepts |
| `--local-ids` | the services recorded in `service.json` files under `--data-dir` (default: the current folder), of those in a status the command accepts |

`--provider` narrows `--all` and `--local-ids`; `--yes` skips the confirmation,
for scripts.

## Change status

| Command | Accepts | Result |
|---|---|---|
| `submit` | `draft`, `rejected`, `suspended` | `pending`, and the platform runs the service's tests, which decide whether it becomes active |
| `enable-testing` | `draft`, `rejected`, `suspended` | `pending`, with no tests run; for [testing through the gateway](testing.md#run-tests-on-the-platform) |
| `withdraw` | `pending`, `rejected` | `draft` |
| `deprecate` | `active` | `deprecated` |
| `delete` | `draft`, `pending`, `review`, `rejected` | removed for good |

```bash
usvc seller services submit acme/chat-api
usvc seller services withdraw acme/chat-api
usvc seller services deprecate 'acme/*' --yes
```

- **Submitting content identical to another of your services does nothing**:
  the command says which service, and the status stays. A draft that duplicates
  one is removed.
- **A service that was ever active cannot be deleted**, whatever its status now.
  Deprecate it instead. `delete --all --dryrun` lists what would go; `--status`
  limits `--all` to one status.
- **A spec can deprecate too**: set `status = "deprecated"` in the offering or
  listing and upload. An active service becomes `deprecated`; a service that was
  never active is deleted ([what an upload does](publish.md#upload)).

## Set visibility

| Visibility | Who finds it |
|---|---|
| `public` | everyone, in the marketplace |
| `unlisted` | anyone with its address; not listed. A new service starts here. |
| `private` | no customer: the service is hidden from the catalog and from service pages, as for a service that backs a platform service |

```bash
usvc seller services set-visibility public acme/chat-api
usvc seller services set-visibility unlisted 'acme/*' --yes
```

`set-visibility` accepts services in `draft`, `pending`, `review`, `rejected`,
`active` and `suspended`. On a service not yet active, it sets the visibility
the service gets when it is.

`private` is set only by the spec: `service_options.default_visibility =
"private"` in the listing, then upload
([listing reference](../reference/listing.md)). `set-visibility` refuses a
private service, and `--all` and `--local-ids` skip private services. To make a
private service public, remove `default_visibility` (or set it to `unlisted`),
upload, and then run `set-visibility public`. Any `default_visibility` in the
spec is applied again at every upload.

## Change a live service without uploading

`services update` changes one service at a time:

```bash
usvc seller services update acme/chat-api --visibility public
usvc seller services update acme/chat-api --set-routing-var model=chat-large
usvc seller services update acme/chat-api --remove-routing-var model
usvc seller services update acme/chat-api --load-routing-vars routing.json
usvc seller services update acme/chat-api --set-price 0.50
usvc seller services update acme/chat-api --set-price input=0.40 --set-price output=1.20
usvc seller services update acme/chat-api --remove-price-field reference
```

- Routing variables and price change only on an `active` service.
- `--set-price` takes `key=value` (merged into the current price), a JSON object,
  or a plain number for a constant price.
- A service made from a template refuses price and routing changes: change the
  parameters and upload instead.
- The next revision that becomes active brings back the price and routing
  variables in its spec. Put lasting changes in the spec.

## Change a live service by uploading

Edit the spec and [upload](publish.md) it again. For a service that is `active`,
the upload does not change the live service: it creates a **revision**, a second
service with the same name that `list` shows with the original's id under
`revision_of`. `service.json` keeps the live service's id.

- Customers keep using the live service while the revision is checked.
- Later uploads update the same revision; there is at most one.
- Submit the revision as usual. When it becomes active, it replaces the live
  service's content, under the live service's id, so subscriptions and
  enrollments carry over.
- A revision that leaves the upstream channels, service type, access interfaces
  and test documents unchanged (a new price, description, logo or other
  document) replaces the content at once on `submit`, without tests.
- Uploading content identical to the live service discards a waiting revision.

Commands that take a name act on both the live service and its revision when
both are in an accepted status: `submit acme/chat-api` submits only the revision,
since the live service is `active`.
