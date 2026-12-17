# File Schemas

The field reference has moved to one page per file and part:

| File or part | Page |
|---|---|
| `provider.toml` | [Provider](reference/provider.md) |
| `offering.toml` | [Offering](reference/offering.md) |
| `listing.toml` | [Listing](reference/listing.md) |
| `upstream_access_config` | [Channels](reference/channels.md) |
| channel `params` | [Parameters](reference/parameters.md) |
| `user_access_interfaces` | [Interfaces](reference/interfaces.md) |
| `list_price`, `payout_price` | [Pricing](reference/pricing.md) |
| `documents` | [Documents](reference/documents.md) |
| `exports`, `customer_access_requests` | [Exports](reference/exports.md) |
| `groups/`, `promotions/` | [Groups and promotions](reference/service-group.md) |
| names | [Names](reference/names.md) |

## Schema: provider_v1 {#schema-provider_v1}

See [Provider](reference/provider.md).

## Schema: offering_v1 {#schema-offering_v1}

See [Offering](reference/offering.md).

### Capabilities {#capabilities}

See [Offering: capabilities](reference/offering.md#capabilities).

### External apps {#external-apps}

See [Offering: external apps](reference/offering.md#external-apps).

### Upstream access channels {#upstream-access-config}

See [Channels](reference/channels.md).

## Schema: listing_v1 {#schema-listing_v1}

See [Listing](reference/listing.md).

### Canonical user access interfaces {#canonical-user-access-interfaces}

See [Interfaces](reference/interfaces.md#canonical-user-access-interfaces).

### Migrating to unitysvc-core 0.3.0 {#migrating-to-unitysvc-core-030}

See [the migration notes](dev-notes/core-0.3.0-migration.md).

## Secrets: seller-owned vs customer-owned

API keys never appear as literal values in a spec — they're **secret
references**, and the **namespace declares who owns the secret**:

| Reference | Owner | Stored in | Used for |
|-----------|-------|-----------|----------|
| `${ secrets.NAME }` | **Seller** | the seller's secret store | Managed services (seller pays the upstream) |
| `${ customer_secrets.NAME }` | **Customer** | the customer's secret store | BYOK (customer brings their own key) |
| `{{ params.X }}`, with `X` a [secret parameter](reference/parameters.md#secret-parameters) | **Customer** | a customer secret the platform creates for the enrollment (or one the customer picks) | A key the customer enters per enrollment (BYOE) |
| `${ customer_secrets.{{ params.X }} }` | **Customer** | the customer's secret store | The older per-enrollment form: the customer enters the secret's name as parameter `X` |

A reference is valid in any channel or server string, typically
`upstream_access_config.<channel>.api_key` (the upstream call), but also
`params.testing_defaults` and `request_transformer` values. The
**namespace**, not the location, is what determines ownership.

## BYOK Services (Bring Your Own Key)

A BYOK service calls the upstream with the **customer's own key**. You reference
it from the offering's `upstream_access_config` using the `customer_secrets`
namespace:

```json
// specs/cohere/command-r/offering.json
{
    "name": "command-r",
    "service_type": "llm",
    "summary": "Cohere's Command R conversational model, via your own API key.",
    "upstream_access_config": {
        "byok": {
            "base_url": "https://api.cohere.com/v2",
            "api_key": "${ customer_secrets.COHERE_API_KEY }",
            "routing_key": { "model": "command-r" }
        }
    }
}
```

That's it: no enrollment parameter for the key. The
`${ customer_secrets.COHERE_API_KEY }` reference **is** the declaration: the
platform auto-detects that the customer must store a secret named
`COHERE_API_KEY`, shows a "Bring your own key" badge, resolves the secret from
the customer's store at routing time, and returns a clear error if it's missing.
Because the customer just stores a secret (no enrollment record), a BYOK service
needs **no enrollment** unless a channel *also* declares required
[enrollment parameters](reference/parameters.md).

A **Managed** service is identical except it uses the seller's own key —
`"api_key": "${ secrets.COHERE_API_KEY }"` — so the seller, not the customer,
provides the credential.

### Local testing

During `usvc seller specs run-tests`, secret references (either namespace) are
resolved from **environment variables**:

```bash
export COHERE_API_KEY="…your key…"
usvc seller specs run-tests cohere/command-r
```

The test runner resolves `${ customer_secrets.COHERE_API_KEY }` (or
`${ secrets.… }`) by looking up `COHERE_API_KEY` in the shell environment — for
secrets in any location (channels, servers, `params.testing_defaults`, request
transformers).

## Secrets for Sensitive Information

API keys and other sensitive credentials must **never** be stored as plain text in data files. Instead, use the secrets reference format to specify credentials that will be securely retrieved at runtime.

### Creating Secrets

Before referencing secrets in your data files, you must create them in the UnitySVC platform:

1. Log in to the UnitySVC website
2. Navigate to **Seller Dashboard** → **Secrets**
3. Click **Create Secret**
4. Enter a name (e.g., `OPENAI_API_KEY`) and the secret value
5. Save the secret

Secret names must:

- Start with a letter or underscore
- Contain only letters, numbers, and underscores
- Be unique within your seller account

### Referencing Secrets in Data Files

Use the `${ secrets.VAR_NAME }` format to reference secrets. Spaces around the variable name are optional.

**Valid formats:**

```
${ secrets.OPENAI_API_KEY }
${secrets.OPENAI_API_KEY}
${ secrets.MY_PROVIDER_KEY }
```

### API Key Fields

The following fields require secrets references (plain text API keys are not allowed):

- `upstream_access_config.<channel>.api_key` and each `servers[].api_key`: API keys for upstream provider access (or one of the [dispositions](reference/channels.md#credentials))
- `upstream_access_config.<channel>.params.testing_defaults.api_key`: a test value for an `api_key` parameter

A user access interface carries no credentials.

### Example Usage

**TOML:**

```toml
[upstream_access_config.managed]
base_url = "https://api.openai.com/v1"
api_key = "${ secrets.OPENAI_API_KEY }"
```

**JSON:**

```json
{
    "upstream_access_config": {
        "managed": {
            "base_url": "https://api.openai.com/v1",
            "api_key": "${ secrets.OPENAI_API_KEY }"
        }
    }
}
```

### How Secrets Work

1. **Upload**: When you upload data files, the `${ secrets.VAR_NAME }` references are validated for correct format and the secret's existence is verified by the backend
2. **Storage**: The reference string is stored as-is in the database (secrets are NOT expanded during upload)
3. **Runtime**: When the API key is actually needed, the platform retrieves the decrypted value from the secure secrets storage

This approach ensures that:

- Sensitive credentials are never exposed in version-controlled files
- Secrets can be rotated without re-uploading data files
- Access to secrets is controlled through the seller dashboard
