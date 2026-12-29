Spec files are committed to git, so they never hold a key. They name a secret,
and the value is stored on the platform.

![The spec names a secret; the platform holds the value and the gateway adds it.](secrets.svg)

## Name it in the spec

| Write | Value comes from | Use for |
|---|---|---|
| `${ secrets.NAME }` | your secret | your upstream key |
| `${ customer_secrets.NAME }` | the customer's secret | their own key or endpoint |
| `${ customer_secrets.NAME ?? default }` | theirs, else `default` | an optional setting |

```json
"api_key": "${ secrets.TRASH_API_KEY }"
```

> **Warning:** Never let a customer's secret set the `base_url` of a channel that sends
> your key. A customer could point it at their own server and receive the key.
> Validation does not catch this.

## Store the value

One at a time:

```bash
usvc seller secrets set TRASH_API_KEY
```

Or all of them from a manifest, a file a shell can `source`. The demo
repository keeps
[`services/seller.secrets.txt`](https://github.com/unitysvc-labs/unitysvc-services-trash-pickup/blob/main/services/seller.secrets.txt):

```bash
# TRASH_API_KEY: key the gateway sends to the demo API.
export TRASH_API_KEY="${TRASH_API_KEY}"
```

```bash
usvc seller secrets upload services/seller.secrets.txt --dry-run
usvc seller secrets upload services/seller.secrets.txt
```

- `"${NAME}"` takes the value from your environment, so the committed file holds
  no key. The upload fails if the variable is unset.
- The `#` lines directly above an entry become the secret's description, which
  customers see when they must supply a secret of that name.
- A trailing `# variable` marks a setting that may be shown again, such as a URL.
- Secrets are shared by all your services. Prefix names, as in `ACME_API_KEY`.

The file name is a convention: the command takes any file. The demo file also
gives a default value, a public demo key committed on purpose. Do not do that
with a real key.

## In CI

The
[shared upload workflows](https://github.com/unitysvc-labs/.github/tree/main/.github/workflows)
that the demo repository calls send `services/seller.secrets.txt` before
uploading. Each `${NAME}` is filled from the GitHub secret or variable of the
same name. If you write your own workflow, run `secrets upload` before
`specs upload`: a `${ secrets.NAME }` you have not stored is refused.

## Test

| Run | Where `NAME` is read from |
|---|---|
| `specs run-tests` (your machine) | the environment variable `NAME`, for both kinds of reference |
| `services run-tests` (platform) | your stored secrets, for both kinds of reference |

The platform has no customer to test with, so it uses **your** secret of the
same name in place of a customer's. Store one for every customer secret your
tests need.

```bash
source services/seller.secrets.txt
usvc seller specs run-tests
```

A failed local test writes a `failed_*.env` file that holds the key in plain
text. Keep `failed_*` out of git.

## More

- [Manage secrets](https://unitysvc-sellers.readthedocs.io/en/latest/tasks/secrets/): manifest syntax and encrypted files.
- [Credentials](https://unitysvc-sellers.readthedocs.io/en/latest/reference/channels/#credentials): every value `api_key` takes.
