# Test a service

A service's connectivity tests and code examples are documents the platform runs
before it accepts the service, and again later. Run them yourself first:

| Run | Command | Calls | Needs |
|---|---|---|---|
| on your machine | `usvc seller specs run-tests` | your upstream directly | the upstream credentials in environment variables |
| on the platform | `usvc seller services run-tests` | the service through the gateway | the service uploaded, and your API key |

Which tests a service needs: [connectivity tests](../reference/documents.md#connectivity-tests).
Who may write their own test scripts, and how to use a ready-made one instead:
[documents](documents.md#who-may-write-test-scripts).

## Write a test script

A test script is a document of category `connectivity_test` or `code_example`,
with `mime_type` `python`, `javascript` or `bash` (a `#!` first line chooses the
interpreter instead):

```toml
[documents."Connectivity test"]
category = "connectivity_test"
mime_type = "bash"
file_path = "connectivity.sh.j2"
```

- **The exit code is the verdict**: 0 passes, anything else fails. Output is
  kept for reading, never matched.
- **A script gets 30 seconds** on your machine.
- **A file ending in `.j2` is a Jinja2 template**, rendered before it runs, once
  for your machine and once for the gateway. It reads:

  | Variable | Value |
  |---|---|
  | `service_base_url` | the address to call: your upstream's `base_url` locally, the gateway address on the platform |
  | `routing_key`, `host`, `region`, ... | the channel's other fields |
  | `local_testing` | true on your machine |
  | `listing`, `offering`, `provider` | the spec files |

  Use `{% if local_testing %}` for what only a direct call to the upstream
  needs, such as a model name the gateway would otherwise add.
- **The key is in the environment** as `UNITYSVC_API_KEY`, never in the script:
  locally the channel's resolved `api_key`, on the platform a key for the
  gateway. A channel whose `api_key` is `__sigv4__` gets its resolved AWS keys
  instead, locally as `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`,
  `AWS_SESSION_TOKEN` and `AWS_DEFAULT_REGION` (those it sets); the other
  `__...__` values set no key.
- `meta.channels` limits a test to some channels, `meta.interfaces` renders a
  code example for one access interface, and `meta.sleep_after_test` (seconds)
  pauses after it runs, for a rate-limited upstream.

```bash
#!/bin/bash
# connectivity.sh.j2
code=$(curl -s -o /dev/null -w '%{http_code}' \
  -H "Authorization: Bearer ${UNITYSVC_API_KEY}" \
  "{{ service_base_url }}/models")
[ "$code" -lt 400 ]
```

`usvc_data file-preset <preset>` prints a preset's script, a good start for your
own.

## Run tests on your machine

```bash
usvc seller specs list-tests acme/chat-api
usvc seller specs run-tests acme/chat-api
```

For each test and each channel it applies to, the command renders the script
with the channel's values, resolves its `${ secrets.NAME }` and
`${ customer_secrets.NAME }` references from environment variables of the same
name ([values for testing](secrets.md#values-for-testing)), and runs it. A test
whose variables are missing is skipped, and says which. Without a name, every
service under the current folder is tested.

| Option | Effect |
|---|---|
| `--category connectivity` | run only connectivity tests |
| `--test-file connectivity.sh.j2` | run only that file |
| `--force` | run again tests that passed before |
| `--fail-fast` | stop at the first failure |
| `--verbose` | show each script's output |
| `--skip-links` | skip the check that each product link in `details.links` answers |

A container channel is tested differently: its images are pulled and started
with Docker on your machine, and each entry is called
([hosted app](../recipes/hosted-app.md#how-to-test)).

### Files a run leaves

- Beside each listing: `listing_<script>.out`, `.err` and `.status` for every
  test that ran. A test whose `.status` is `pass` is skipped next time unless
  you pass `--force`.
- In the folder you ran from, for each failed test: `failed_<service>_...` (the
  rendered script) with `.out`, `.err` and `.env`. **The `.env` file holds the
  upstream key in plain text** (`UNITYSVC_API_KEY=...`, or the AWS keys of a
  `__sigv4__` channel), so that
  `source failed_....env` reproduces the run. Delete these files when done, and
  keep them out of git:

```text
# .gitignore
*.out
*.err
*.status
failed_*
```

- In the service's `service.json`: `upstream_test_status`, `pass` or `fail`,
  from its connectivity tests.

### Local results do not gate upload

`specs upload` does not read local results. When a connectivity test fails,
`run-tests` says that `specs upload` will skip the service and suggests an
`--ignore-test-status` option: neither is true. The service is uploaded, and
that option does not exist. Check the result yourself before uploading, for
example in CI:

```bash
usvc seller specs run-tests --category connectivity && usvc seller specs upload
```

`run-tests` exits with 1 when a test fails or a product link does not answer.
A test skipped for a missing environment variable does not fail the run, so set
the variables in CI too.

## Run tests on the platform

After an upload, the platform can run the same documents through the gateway:

```bash
usvc seller services run-tests acme/chat-api
usvc seller services show-test-results acme/chat-api
```

`run-tests` waits for the result (up to `--timeout`, 600 seconds) and prints one
row per document and access interface. Like the local run, it skips documents
that passed before unless you pass `--force`; `--category`, `--test-file` and
`--document-id` narrow it. It skips `active` services unless you pass
`--include-active` or name one with `--id`.

`run-tests` works on a draft. For the run, the platform makes a service that
does not route traffic (`draft`, `rejected`) routable, and restores its status
afterwards:

```bash
usvc seller services run-tests acme/chat-api --force
usvc seller services submit acme/chat-api
```

`submit` runs the tests that decide whether the service is accepted
([submit](publish.md#submit)).

To call a draft through the gateway yourself, outside a test run, make it
routable first, and put it back before you submit it, since `submit` refuses a
`pending` service:

```bash
usvc seller services enable-testing acme/chat-api
# call the service
usvc seller services withdraw acme/chat-api
```

`show-test-results` lists the platform's runs for a service, from every source:
submission, `run-tests` and the platform's own later checks. `--run <id>` shows
one run's output.

## Skip a test

To stop a document from running, on your machine and on the platform, set its
`meta.test.status` to `skip` in the spec:

```toml
[documents."Code example".meta.test]
status = "skip"
```

Removing that line and uploading does not unskip a document whose file is
unchanged: the platform keeps the skip. Run `unskip-test`, below.

For a service already uploaded, a code example can be skipped on the platform's
copy. The platform refuses to skip a connectivity test this way; skip one in the
spec and upload, if you must.

```bash
usvc seller services list-tests acme/chat-api      # doc_id: the first 8 characters
usvc seller services show-test 6c55d6d9            # id: the full document id
usvc seller services skip-test <full-document-id>
usvc seller services unskip-test <full-document-id>
```

`skip-test` and `unskip-test` need the full id. `list-tests` shows only its first
8 characters; `show-test` with those characters prints the full id, and
`services show acme/chat-api --format json` lists every document with its full
`id`. `unskip-test` also clears the document's recorded runs, so it runs again.

A connectivity test skipped in the spec still counts as the listing's
connectivity test, but not as the test that a `me_bound` channel without an
endpoint, or a container channel, needs
([publish rules](publish.md#check-before-uploading)).
