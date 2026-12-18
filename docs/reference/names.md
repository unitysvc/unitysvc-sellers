# Names

The rules for the names in a spec: the service name, the provider name, channel
names, interface names, and the gateway path in a `base_url`. 
Citations name the file and function in unitysvc-core <!-- core-version -->0.3.28<!-- /core-version --> (core). A rule marked *checked at upload* is applied by the platform when you upload, not by `usvc seller specs validate`.

## The service name is `listing.name`

A service is named by its listing's `name`, written as is. The gateway routes
by it, the CLI selects by it, and `{{ service_name }}` in a `base_url` renders
to it. `offering.name` is the upstream's own name for the thing you resell (a
model id at the provider's API, say) and never becomes the service name.

```toml
# offering.toml: the upstream's name
name = "command-r-plus"

# listing.toml: the service name
name = "cohere/command-r-plus"
```

### Grammar {#grammar}

A service name has the form `<name>[@<variant>]` (core
`models/validators.py`, `validate_service_identifier`):

| Rule | Detail |
|---|---|
| `@` | At most one. It separates the name from an optional variant tag. |
| Segments | `<name>` is one or more `/`-separated segments. No empty segment, so no leading, trailing or doubled `/`. |
| Characters | Letters, digits, `.`, `-`, `_`; each segment starts with a letter or digit. |
| Length | Each segment of `<name>` has at least 2 characters. Variant segments have no minimum. |

```toml
# Accepted
name = "cohere/command-r-plus"
name = "cohere/command-r-plus@byok"
name = "huggingface/Qwen/Qwen2.5-Coder-7B-Instruct"

# Refused
name = "co/x"          # a one-character segment
name = "a@b@c"         # two '@'
name = "trailing/"     # an empty segment
name = "with space"    # a space
name = "-leading-dash" # starts with '-'
```

### Namespaced and top-level names {#namespaced-and-top-level-names}

A name with a `/` before any `@` is namespaced, and its first segment must be
your provider's `name` (core `validator.py`, `_namespace_errors`; also
checked at upload). A name with no `/` is top-level.

A member of a platform service is named `<platform>/<provider>/...`: its
provider's `name` is the **second** segment. The upload accepts that form.
`specs validate`, run where it finds the provider's file, checks only the first
segment and reports it.

## Provider names {#provider-names}

`provider.name` takes letters, digits, `.`, `-` and `_`, starts and ends with a
letter or digit, and has no `/` (core `models/validators.py`, `validate_name`).

## Channel names {#channel-names}

A channel name is a key of `upstream_access_config` and of a channel-keyed
price. It follows the segment grammar above, but a single character is allowed
and `@` is not, since `@` selects a channel in `<name>@<channel>` (core
`models/validators.py`, `validate_channel_name`; checked for every key at
`models/channel.py`, `_validate_names`).

## Interface names {#interface-names}

A key of `user_access_interfaces` matches `^[a-z0-9][a-z0-9_-]*$` (core
`models/validators.py`, `_INTERFACE_NAME_PATTERN`).

## Gateway paths in `base_url` {#gateway-paths}

An interface's `base_url` on the API gateway starts with
`${API_GATEWAY_BASE_URL}/`. Write the path as `{{ service_name }}`, which the
platform renders to the listing's name; it is the only template an interface
may use (see [Interfaces](interfaces.md#canonical-user-access-interfaces)).

```toml
base_url = "${API_GATEWAY_BASE_URL}/{{ service_name }}"
base_url = "${API_GATEWAY_BASE_URL}/{{ service_name }}/v1/chat/completions"
base_url = "${API_GATEWAY_BASE_URL}/a/cohere-latest"
```

A literal first segment of two or more characters is also accepted, with
listings told apart by `routing_key` (core `models/validators.py`, `validate_listing_gateway_base_urls`).

### Reserved prefixes {#reserved-prefixes}

- **One-character first segments** are reserved for the platform. Only `a` is
  open to listings, and the rest of the path after `a/` must follow the name
  grammar, so `a/` alone and `a/x` are refused (core
  `models/validators.py`, `validate_listing_gateway_base_urls`).
- **`/p/<route>`** is the address of a platform service. Only a listing under
  `platform-services/` may use it, written exactly
  `${API_GATEWAY_BASE_URL}/p/<route>` with one route shared by all its
  interfaces (core `models/validators.py`, `_PLATFORM_BASE_URL_RE`,
  `validate_platform_listing_base_urls`).

```toml
# Refused
base_url = "${API_GATEWAY_BASE_URL}/u/{{ service_name }}"   # one-letter prefix other than a
base_url = "${API_GATEWAY_BASE_URL}/p/cohere"               # /p outside platform-services/
base_url = "${API_GATEWAY_BASE_URL}/{{ params.endpoint }}"   # a per-enrollment value
base_url = "https://api.cohere.com/v2"                       # not a gateway address
```

## Selecting services by name on the CLI {#cli-selection}

Commands that take a service `NAME` match it against the service name as a
shell-style pattern: case-sensitive, with `*` spanning `/`, and `%` accepted
for `*` so the pattern needs no quoting (sellers
`src/unitysvc_sellers/utils.py`, `service_name_matches`). A literal name
matches one service; `cohere/*` matches a provider's namespaced services.

```bash
usvc seller specs upload 'cohere/*'
usvc seller services submit cohere/%
```

The `services` commands that take `--all` or `--local-ids` also take
`--provider`, which filters by provider and so reaches top-level services that
no `provider/*` pattern matches.
