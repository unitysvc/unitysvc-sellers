# Manage secrets

A spec never holds a credential. It refers to one by name, and the value is
stored on the platform as one of your secrets. The spec keeps the reference, so
setting a new value under the same name takes effect without another upload.
[What a secret is](https://unitysvc.com/docs?audience=seller&topic=secret)

## Refer to a secret in a spec

| Reference | Value comes from |
|---|---|
| `${ secrets.NAME }` | your secret `NAME` |
| `${ customer_secrets.NAME }` | the customer's secret `NAME` |
| `${ customer_secrets.NAME ?? default }` | the customer's secret, else `default` |

Where references may appear, and the other values an `api_key` takes:
[credentials](../reference/channels.md#credentials). A required
`${ secrets.NAME }` must exist among your secrets when you upload.

## Set one secret

```bash
usvc seller secrets set UPSTREAM_API_KEY
```

The value is read from `--value`, else from piped input, else asked for without
echo. Setting a name that exists replaces its value. All your services share
one set of names, so give each a prefix of its own (`ACME_BASE_URL` rather than
`BASE_URL`).

- `--description` (Markdown) is shown to customers who must supply a secret of
  that name. Leaving it out keeps the existing description.
- `--variable` stores a **variable**: its value is shown back by `list` and
  `show`, for settings that are not secret, such as a base URL. It applies only
  when the name is created; to turn a secret into a variable, delete it and set
  it again.

```bash
usvc seller secrets list
usvc seller secrets show UPSTREAM_API_KEY
usvc seller secrets delete UPSTREAM_API_KEY
```

A secret's value is never shown again. Deleting a secret breaks every service
that requires it, at once.

## Keep them in a manifest

To set many at once, keep a manifest file in the repository and upload it:

```bash
usvc seller secrets upload .env.example
usvc seller secrets upload .env.example --dry-run   # list what it would set
```

There is no default file name: give the file, or `-` (or nothing) with the
content piped in, for example from a decryption tool:

```bash
sops -d secrets.enc.env | usvc seller secrets upload -
```

### Syntax

The file is the kind a shell can `source`:

```bash
# Your Acme API key, from https://acme.example/settings/keys.
export ACME_API_KEY="${ACME_API_KEY}"

# Acme's API address. Leave it unset to use the public one.
ACME_BASE_URL="${ACME_BASE_URL:-https://api.acme.example}"   # variable

# Not described: a blank line ends a comment block.

NOTIFY_FROM=alerts@acme.example   # variable
```

- One `NAME=value` per line, with or without `export`. A name starts with a
  letter or `_` and holds letters, digits and `_`.
- The `#` lines directly above an entry are its description. A blank line ends a
  block, so a header comment followed by a blank line describes nothing.
- A trailing `# variable` makes that entry a variable. Any other trailing
  comment is ignored.
- Values:

  | Written as | Value |
  |---|---|
  | `'text'` | `text`, as written |
  | `"text"` or `text` | `text`, expanded as below |
  | `${NAME}` | the environment variable `NAME`; the upload fails if it is unset or empty |
  | `${NAME:-default}` | the environment variable `NAME` if set and not empty, else `default` (`${NAME:-}` allows empty) |

  Only a value that is entirely `${...}` is expanded; anything else is kept as
  written.

- Every entry is set, an empty value included. When a name appears twice, the
  last one counts.

`${NAME}` lets one committed file carry real credentials without holding them:
in CI, put the value in the CI system's secret store and expose it as an
environment variable; when it is missing, the upload fails instead of storing
an empty secret.

## Values for testing

The two test runs read secrets from different places
([test a service](testing.md)):

- **On your machine** (`specs run-tests`), every reference, `secrets.NAME` and
  `customer_secrets.NAME` alike, reads the environment variable `NAME`. A
  reference with `?? default` uses the default when the variable is unset.
  `source` the manifest, or export the variables, before running.
- **On the platform** (the tests that follow a submission, and
  `services run-tests`), `customer_secrets.NAME` reads your own secret `NAME`,
  since no customer is involved; with no such secret, the `?? default` is used.
  With neither, the reference cannot be resolved. So set a secret, with a value
  you can test against, for every customer secret your tests need.
