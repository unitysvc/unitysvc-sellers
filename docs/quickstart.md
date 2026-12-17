# Quick Start

From an empty folder to a service submitted for review: install the package,
set your key, write one service, validate it, upload it and submit it.

The service here is the smallest kind there is: an
[external listing](recipes/external-listing.md), a product customers use and pay
for at your own site. It needs no upstream, no secret and no test script. For
other kinds of service, pick a [service model](choose/service-models.md) and
follow its recipe.

## 1. Install

Python 3.11 or later:

```bash
pip install unitysvc-sellers
usvc seller --version
```

The package installs the `usvc` command, and `usvc seller` is the seller part
of it. The same commands also answer to the older name `usvc_seller`.

## 2. Set your seller API key

You need a seller account on [unitysvc.com](https://unitysvc.com)
([becoming a seller](https://unitysvc.com/docs?audience=seller&topic=seller)).
With that account selected, create an API key under **Developer → API Keys**
([API keys](https://unitysvc.com/docs?audience=seller&topic=api-key)). The key
says which seller you are, so nothing else is needed:

```bash
export UNITYSVC_SELLER_API_KEY="svcpass_..."
```

The commands talk to `https://seller.unitysvc.com/v1` unless
`UNITYSVC_SELLER_API_URL` names another address. Only the commands that reach
the platform need the key; `specs validate` and `specs format` work offline.

## 3. Write the service

A service is a folder under `specs/` holding three files. The folder path is
the service name, `<provider>/<service>`:

```bash
mkdir -p specs/acme/notes-app
```

Write these three files into it. Replace `acme` with your own provider name, in
the folder name, the provider `name` and the listing `name`.

=== "provider.toml"

    ```toml
    --8<-- "docs/examples/external-listing/specs/acme/notes-app/provider.toml"
    ```

    1.  Your provider name: [provider names](reference/names.md#provider-names).
    2.  An omitted status is `draft`, which upload refuses: [listing rules](reference/listing.md#rules).

=== "offering.toml"

    ```toml
    --8<-- "docs/examples/external-listing/specs/acme/notes-app/offering.toml"
    ```

    1.  The product's own name: [offering rules](reference/offering.md#rules).
    2.  Where customers go: [external apps](reference/offering.md#external-apps).

=== "listing.toml"

    ```toml
    --8<-- "docs/examples/external-listing/specs/acme/notes-app/listing.toml"
    ```

    1.  The service name, equal to the folder path: [names](reference/names.md#the-service-name-is-listingname).
    2.  Set `ready` in all three files: [listing rules](reference/listing.md#rules).

JSON works as well as TOML; see [files and formats](tasks/repository.md#file-formats).

## 4. Validate

Run from the folder that holds `specs/`:

```bash
usvc seller specs validate
usvc seller specs format specs
```

`validate` checks the three files against the schemas and checks that the
folder path equals the listing name. `format` rewrites the files in their
canonical form, so later diffs stay small.

## 5. Upload and submit

```bash
usvc seller specs upload acme/notes-app --submit
```

The upload creates the service on the platform and writes its id to
`specs/acme/notes-app/service.json`. Commit that file: the next upload updates
this service. If you copy the folder to start another service, delete the
copied `service.json`, or the upload renames this one
([service.json](tasks/publish.md#servicejson)).

`--submit` sends the service for review in the same step. It is `pending` while
the platform runs its checks (for this service, that its product links answer),
then `review` while it waits for approval, or `active`, or `rejected`. Follow it
with:

```bash
usvc seller services show acme/notes-app
```

An approved service starts `unlisted`: customers with its link can use it, but
it is not in the catalog. To list it:

```bash
usvc seller services set-visibility public acme/notes-app
```

## Next

- [Service models](choose/service-models.md): which recipe fits your service.
- [Test a service](tasks/testing.md) before you upload one that calls an upstream.
- [Publish](tasks/publish.md): uploading in CI, and what upload checks.
- [Operate](tasks/operate.md): statuses, visibility and changes to live services.
