# Publish

Publishing takes a service from your repository to the marketplace:

1. [Check the specs](#check-before-uploading) on your machine.
2. [Upload](#upload) them; each service becomes a `draft`.
3. [Submit](#submit) it; the platform tests it and decides.
4. [Make it public](operate.md#set-visibility) when you are ready.

Upload and submit need your API key in `UNITYSVC_SELLER_API_KEY`
([API keys](https://unitysvc.com/docs?audience=seller&topic=api-key)). The
statuses a service passes through:
[service](https://unitysvc.com/docs?audience=seller&topic=service).

## Check before uploading

`specs upload` does not run `specs validate`. Run the checks yourself, from the
repository root:

```bash
usvc seller specs validate
usvc seller specs format --check specs
usvc seller specs run-tests
```

`run-tests` is described in [testing](testing.md); its results do not stop an
upload.

Some rules are checked only by the platform, on upload or on submit. A service
that breaks one fails there, so check them before you upload:

- **`status` is `ready`** (or `deprecated`) in the provider, offering and
  listing files. A missing `status` counts as `draft`, and a service with any
  `draft` file is refused on upload.
- **A channel reached through the gateway needs `user_access_interfaces`** in the
  listing.
- **A `me_bound` channel without an endpoint** (no `base_url`, `host`, `bucket`
  or `s3_endpoint`), and a container channel, in a listing without
  `user_access_interfaces`, need a connectivity test that runs for them: one with
  no `meta.channels`, or one that names the channel there. A skipped test does
  not count.
- **A container channel stands alone**: an offering with a container channel has
  no other active channel.
- **A channel-keyed `list_price` names real channels**: each channel it prices,
  and its `default`, is a channel of the offering.
- **A service with channels has an active connectivity test** in its listing
  ([connectivity tests](../reference/documents.md#connectivity-tests)). A
  skipped test counts here.

## Upload

```bash
usvc seller specs upload                    # every service under the current folder
usvc seller specs upload acme/chat-api      # one service
usvc seller specs upload 'acme/*'           # services whose name matches
```

The name is the service name (`listing.name`), and may be a pattern. For each
service folder, upload packs the three files and the files they depend on into a
[spec ZIP](#your-files-are-kept-spec-zips) and sends it. The platform renders
`.j2` files (test scripts and code examples stay templates) and stores the
service and the files. The command waits until it has done so, and prints each
service as ingested, with its id, or failed, with the reason.

What an upload does depends on the service the platform already has under that
name:

| Existing service | Upload with changed content | Upload with `status = "deprecated"` |
|---|---|---|
| none | a new `draft` service | nothing |
| `draft`, `pending`, `rejected` | content replaced; status back to `draft` | the service is deleted |
| `review` | content replaced; status back to `draft` (unchanged content keeps `review`) | the service is deleted |
| `active` | a [revision](operate.md#change-a-live-service-by-uploading); the live service is untouched | the service becomes `deprecated` |
| `deprecated` | a revision, which brings the service back when it becomes active (also for unchanged content) | it stays `deprecated` |
| `suspended` | a revision, as for `deprecated`; unchanged content leaves the service `suspended` | the service becomes `deprecated` |

A name that another seller has active is refused. To change a service made from
a template, change its parameters ([many services](many-services.md)), or turn
it into a hand-written folder and upload that
([leaving a template](many-services.md#leave-a-template)).

### `service.json`

After a service is stored, upload writes its id to `service.json` in its folder:

```json
{
  "service_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

Commit it. On upload the platform looks first for your service with the
listing's name. When there are several, it takes an `active` one, else one that is
not `deprecated` or `suspended`; the id chooses only among equals. When you have
no service of that name, it uses the service this id names, and renames it.
So:

- renaming a service in its spec, keeping `service.json`, renames that service;
- a copied folder that keeps the original's `service.json` and gets a new name
  renames the original. To publish a copy, give it a new name **and** delete the
  copied `service.json`;
- deleting `service.json` alone does not create a new service while one of that
  name exists.

For a revision, the file keeps the id of the live service.

The committed ids are those of the production platform. An upload to another
address (`UNITYSVC_SELLER_API_URL`, for example staging) finds services by name
and never changes a `service.json` that already has an id.

`usvc seller specs validate --has-service-id` fails when a service has no
`service.json` with an id, for example before a release that must only update
existing services.

## Your files are kept: spec ZIPs

`specs upload` sends each service folder, [pooled services](publish-platform-services.md)
included, as a spec ZIP. The platform stores the files and gives them back:

```bash
usvc seller services download-specs acme/chat-api           # get the files back as a ZIP
usvc seller services download-specs acme/chat-api --unpack  # or as a folder to edit
```

[Param files](many-services.md) are not packed: they are sent as their template
and parameters. A folder that cannot be packed, or is over the ZIP limits, fails
with the reason and is not sent any other way.

A ZIP holds the provider, offering and listing files and the files they depend
on, byte for byte. A shared file from outside the folder (such as
`../../../docs/tutorial.md`) is copied in under `shared/`, and the references
to it are rewritten in the copy only; your files are not changed. Unrelated
files, generators and `service.json` are left out, and a reference to a hidden
or credential file is refused. The platform limits a ZIP to 20 MB, 200 files,
10 MB per file and 50 MB unpacked.

The platform checks the files after it accepts the ZIP, so a problem in them
shows as a failed upload that lists what is wrong, and nothing is saved.

```bash
usvc seller specs pack                      # write packed/<name>.spec.zip
usvc seller specs validate packed/acme/chat-api.spec.zip
usvc seller specs unpack packed/acme/chat-api.spec.zip --output-dir /tmp/chat-api
usvc seller specs upload packed/acme/chat-api.spec.zip
```

A service can also live in the repository as a ZIP:

| Layout | Identity file |
|---|---|
| `specs/<name>/` | `specs/<name>/service.json` |
| `specs/<name>.spec.zip` | `specs/<name>.service.json` |

`upload` and `validate` find both. Other ZIPs, and anything inside a service's
folder, are not services. A service written in two layouts stops the upload
before anything is sent.

The identity file stays outside the ZIP, so one ZIP can be sent to several
platforms, each with its own file:

```bash
usvc seller specs upload packed/acme/chat-api.spec.zip --sidecar staging.service.json
```

`services download-specs` works for services uploaded as ZIPs. It writes
`<name>.spec.zip` and `<name>.service.json` under the current directory, or where
`--output` says. With `--unpack` it writes the service folder and its identity
file instead: `<name>/`, or `pooled-services/<name>/` for a
[pooled service](publish-platform-services.md). It changes nothing if a file
there differs, or its identity file names another service, unless you pass
`--force`.

### The first upload after upgrading

Versions before 0.3.37 sent folders without their files unless asked to. The
next upload of such a service stores them, even when nothing else
changed, and `--state` sends it again by itself. For an unchanged `active`
service this makes a [revision](operate.md#change-a-live-service-by-uploading)
that differs only in its stored files: with `--submit` it is merged at once,
without tests; without `--submit` it stays a draft until you submit it.
`--since` does not send unchanged services.

A service that was uploaded with its files can no longer be moved to a
[template](many-services.md) by uploading a param file.

### Send without files: `--no-source`

```bash
usvc seller specs upload --no-source
```

Service folders are uploaded without their files, so these services **cannot be
revised online**. You can still revise them by uploading again.

- It does not remove files that are already stored while a service's content is
  unchanged; the platform drops them only when a revision with new content
  replaces the old one.
- Param files are not affected: they are sent as template and parameters, which
  can be edited online. The command says which.
- A `.spec.zip` always stores its files, so the command refuses it.
- `--state` sends a service again when you switch the flag on or off. `--since`
  compares files only, so switching the flag alone sends nothing.

## Submit

```bash
usvc seller services submit acme/chat-api
```

`submit` checks the service, sets it to `pending` and starts the platform's tests.
The result is one of:

- `active`: the service is live, with the visibility its spec asks for
  (`unlisted` when it asks none);
- `review`: the tests passed and the service waits for the platform's review;
- `rejected`: a check or a test failed. `services show acme/chat-api` gives the
  reason, and `services show-test-results acme/chat-api` the test output. Fix
  the spec, upload, and submit again.

To submit as part of the upload, pass `--submit`:

```bash
usvc seller specs upload acme/chat-api --submit
```

`--submit` submits each service the upload leaves as a `draft`. Without it,
services stay drafts until you submit them.

You can test a draft through the gateway before submitting it:
[testing on the platform](testing.md#run-tests-on-the-platform).

## Wait for the decision

The platform's decision comes after the upload returns. To wait for it, for
example in CI:

```bash
usvc seller specs upload --submit --wait-for-test 40m --report tests.md
```

After the upload, the command waits up to the given time (`90`, `90s`, `40m`,
`2h`) for each service it sent, and exits with 1 unless every one is accepted.
It needs `--submit`.

- **Accepted**: the service became `active` or `review`.
- **Rejected**: the tests ran and the platform refused the service; the output
  lists the failed documents and their errors.
- **Error**: the tests could not run.
- **Timeout**: no decision in time.
- **Skipped**: the service is `deprecated` or `suspended`, so it is not tested.
  This is not a failure.

An upload that changes nothing, and a revision that replaces the live content at
once, start no tests. For those, the command runs the service's tests again (as
`services run-tests --force` does) and reports passed or failed, so a service
that stopped working does not pass because nothing ran.

`--report FILE` writes the same lines to a file. It holds the platform's
messages, never a script or its environment.

## Upload only what changed

`specs upload` sends every service it finds, even unchanged ones. For a large
repository, send only what changed. Both options below compare each service's
**authored files**: how it is sent (ZIP, `--no-source`, template) and the paths and
bytes of its files and of the files they refer to. A change of formatting alone
counts. `service.json` does not, nor does a ZIP's compression. With
`--no-source`, a preset that expands differently after an upgrade counts too
(the platform expands the presets of a ZIP). With `--state` so does a newer version of an unpinned platform
[template](many-services.md#templates-of-other-accounts). They read no files
from the platform.

### Since the last upload: `--state`

```bash
usvc seller specs upload --submit --state upload-state.json
```

The state file records, for each service, a fingerprint of what was last sent and whether the
platform stored it. The next run skips a service whose files are unchanged and
whose last upload was stored; it sends everything else.

- With no file, everything is sent and the file is created. The file is written
  at the end, also after a run that partly failed.
- A failed upload is sent again on the next run.
- Without `--wait-for-test`, the file records the upload, not the platform's
  decision: a service rejected later is not sent again until it changes. With
  `--wait-for-test`, a service whose tests did not pass is sent again.
- Before skipping anything, the command lists the services the platform has, and
  sends again any it lacks. `--no-verify-remote` skips that check.
- `--force` sends everything and rewrites the file. Run it now and then: the
  file cannot see changes made on the platform directly.
- A service uploaded without `--submit`, then with it, is sent again so it is
  submitted. An upload of some services leaves the others' records alone; an
  upload of every service drops the records of services that are gone.
- A file written for another platform address or by another version of the
  command is ignored, and the run says so.

The file stays on your machine. In CI, keep it between runs yourself, for
example as a workflow artifact. A relative path is relative to the folder you
run the command in.

### Since a branch point: `--since`

For a pull request's check, send what the pull request changed:

```bash
usvc seller specs upload --submit --since origin/main --wait-for-test 40m --report tests.md
```

- The comparison is with the commit where the branch left `origin/main`, so
  later changes on `origin/main` are not sent.
- Uncommitted changes count.
- A changed template or shared file sends every service that uses it.
  A changed `service.json` alone sends nothing.
- Nothing is remembered between runs. `--since` cannot be used with `--state`.
- The command needs the git history: in GitHub Actions, check out with
  `fetch-depth: 0`.

Use `--since` for the check on a pull request and `--state` for the upload after
the merge.

## After publishing

- Manage live services, visibility and revisions: [operate](operate.md).
- Promotions and service groups are uploaded with their own commands:
  [promotions and groups](catalog-extras.md).
- Accounts, invoices and payouts:
  [seller](https://unitysvc.com/docs?audience=seller&topic=seller) and
  [invoices and payouts](https://unitysvc.com/docs?audience=seller&topic=invoices-payouts).
