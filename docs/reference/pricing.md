# Pricing

Two fields hold a price: the offering's `payout_price` (what the platform pays
you) and the listing's `list_price` (what the customer pays). Both take the
same price object, chosen by its `type`, and each file's `currency` says what
the amounts are in. 
Citations name the file and function in unitysvc-core <!-- core-version -->0.3.29<!-- /core-version --> (core). A rule marked *checked at upload* is applied by the platform when you upload, not by `usvc seller specs validate`.

## Rules {#rules}

- **Amounts are strings or integers.** A float is refused, so write `"0.50"`,
  not `0.50` (core `models/pricing.py`, `_validate_price_string`, `_validate_amount_string`).
- **Token prices** give `price`, or both `input` and `output`. With `input` and
  `output` only, `price` is filled with the summary `(input + 4 × output) / 5`
  (core `models/pricing.py`, `validate_price_fields`).
- **`revenue_share`** pays you a percentage of what the customer was charged,
  so it suits `payout_price` (core `models/pricing.py`, `RevenueSharePriceData`).
- **`expr`** is meant for `payout_price`, where its result needs no explanation
  to a customer (core `models/pricing.py`, `ExprPriceData`).
- **`base_cost`** is a `list_price` type only, and prices a container channel:
  see [base_cost](#basecostpricedata) (core `base_cost.py`, `validate_base_cost_list_price`, `validate_base_cost_payout_price`).
- **`channel`**: `default` must be one of `channels` (core
  `models/pricing.py`, `_validate_default_and_price`). In a `list_price`, every channel it names must be a
  channel of the offering (checked at upload).

## Price types {#price-types}

| `type` | Model | Charges |
|---|---|---|
| `one_million_tokens`, `one_thousand_tokens`, `one_token` | [TokenPriceData](#tokenpricedata) | per token |
| `one_second`, `one_minute`, `one_hour`, `one_day`, `one_month` | [TimePriceData](#timepricedata) | per unit of time |
| `one_byte`, `one_kilobyte`, `one_megabyte`, `one_gigabyte` | [DataPriceData](#datapricedata) | per unit of data |
| `one_thousand`, `one_million` | [CountPriceData](#countpricedata) | per count |
| `one_character`, `one_thousand_characters`, `one_million_characters` | [CharacterPriceData](#characterpricedata) | per character |
| `image` | [ImagePriceData](#imagepricedata) | per image |
| `step` | [StepPriceData](#steppricedata) | per step |
| `constant` | [ConstantPriceData](#constantpricedata) | a fixed amount |
| `revenue_share` | [RevenueSharePriceData](#revenuesharepricedata) | a share of the customer charge |
| `base_cost` | [BaseCostPriceData](#basecostpricedata) | the platform's cost of a container size |
| `add`, `multiply`, `max`, `min`, `first` | [AddPriceData](#addpricedata) and the next four | a combination of other prices |
| `tiered`, `graduated` | [TieredPriceData](#tieredpricedata), [GraduatedPriceData](#graduatedpricedata) | by tiers of a metric |
| `expr` | [ExprPriceData](#exprpricedata) | an arithmetic expression |
| `channel` | [ChannelPriceData](#channelpricedata) | a price per channel |

## Metrics and `based_on` {#based-on}

`tiered`, `graduated` and `expr` read a metric by name, resolved in this order
(core `models/pricing.py`, `_get_metric_value`):

1. `request_count` or `customer_charge`.
2. A unit of an equivalence group, converted from whichever unit of the group
   the usage reports.
3. A usage field.
4. An arithmetic expression over these names, with `+`, `-`, `*`, `/` and
   numbers.

The equivalence groups (core `models/pricing.py`, `EQUIVALENCE_GROUPS`):

| Group | Units |
|---|---|
| time | `one_second`, `one_minute`, `one_hour`, `one_day`, `one_month` (30 days) |
| tokens | `one_token`, `one_thousand_tokens`, `one_million_tokens` |
| data | `one_byte`, `one_kilobyte`, `one_megabyte`, `one_gigabyte` (powers of 1024) |
| count | `count`, `one_thousand`, `one_million` |
| characters | `one_character`, `one_thousand_characters`, `one_million_characters` |

## The `description` {#description}

The marketplace parses a price's `description` to style its parts. It matters most where `type`
carries no unit a customer counts: a `channel` price, and a `constant` price
that is really per message, say.

```
[ "~~" old-price "~~" ]  amount  [ ("/" | "per") unit ]  [ "~"[intent] badge ]*  [ "|" hover note ]
```

- **Unit.** After `/` or `per`, at most 24 characters; a longer one is left as
  text.
- **Badges.** `~intent text`, at most 16 characters. The intent sets the
  colour: a bare `~` (a saving), `~deal` (urgency), `~coupon` (conditional),
  `~info` (a plain label). An unknown intent reads as `~info`. A price may
  carry several badges.
- **`|`** ends the parsed part: everything after it is the hover note, as
  written.
- **`~~old~~`**, first, strikes through a superseded price.
- An all-caps aside of at most 16 characters after an em dash (`Free — BYOK`)
  is still read as a default badge.
- Anything the parser does not recognize, two prices in one string for
  instance, shows as one line, as written.

```json
{
    "type": "constant",
    "price": "0.001",
    "description": "~~$0.002~~ $0.001 / message ~deal SALE | first 1,000 messages each month are free"
}
```

The platform never computes a discount: a struck price or a `SALE` badge is
your own claim.

## Leaf prices

### TokenPriceData

<!-- fields:TokenPriceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `price` | string |  |  | Summary price per unit of type, for marketplace comparison. For unified pricing, this is the billing rate. For separate input/output pricing, this is a representative price for sorting/filtering. |
| `description` | string |  |  | Human-readable description of the pricing model |
| `reference` | string |  |  | URL to upstream provider's pricing page |
| `type` | one of `one_million_tokens`, `one_thousand_tokens`, `one_token` |  | `one_million_tokens` | The token unit the prices are per: one_million_tokens (the default), one_thousand_tokens or one_token |
| `input` | string |  |  | Price of input tokens, per unit of type |
| `cached_input` | string |  |  | Price of cached input tokens, per unit of type; the input price when omitted |
| `output` | string |  |  | Price of output tokens, per unit of type |
<!-- /fields -->

### TimePriceData

<!-- fields:TimePriceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `price` | string | yes |  | Price per one unit of the specified type |
| `description` | string |  |  | Human-readable description of the pricing model |
| `reference` | string |  |  | URL to upstream provider's pricing page |
| `type` | one of `one_second`, `one_minute`, `one_hour`, `one_day`, `one_month` |  | `one_second` | The time unit price is per (default one_second; one_month is 30 days); usage in any time unit is converted |
<!-- /fields -->

### DataPriceData

<!-- fields:DataPriceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `price` | string | yes |  | Price per one unit of the specified type |
| `description` | string |  |  | Human-readable description of the pricing model |
| `reference` | string |  |  | URL to upstream provider's pricing page |
| `type` | one of `one_byte`, `one_kilobyte`, `one_megabyte`, `one_gigabyte` |  | `one_megabyte` | The data unit price is per (default one_megabyte); a kilobyte is 1024 bytes |
| `based_on` | one of `bytes_out`, `bytes_in`, `bytes_total` |  | `bytes_out` | Which byte counter to price. Defaults to egress, the conventional billable direction; 'bytes_total' sums both. |
<!-- /fields -->

### CountPriceData

<!-- fields:CountPriceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `price` | string | yes |  | Price per one unit of the specified type |
| `description` | string |  |  | Human-readable description of the pricing model |
| `reference` | string |  |  | URL to upstream provider's pricing page |
| `type` | one of `one_thousand`, `one_million` |  | `one_thousand` | The count unit price is per: one_thousand (the default) or one_million |
<!-- /fields -->

### CharacterPriceData

<!-- fields:CharacterPriceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `price` | string | yes |  | Price per one unit of the specified type |
| `description` | string |  |  | Human-readable description of the pricing model |
| `reference` | string |  |  | URL to upstream provider's pricing page |
| `type` | one of `one_character`, `one_thousand_characters`, `one_million_characters` |  | `one_million_characters` | The character unit price is per (default one_million_characters) |
<!-- /fields -->

### ImagePriceData

<!-- fields:ImagePriceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `price` | string | yes |  | Price per image |
| `description` | string |  |  | Human-readable description of the pricing model |
| `reference` | string |  |  | URL to upstream provider's pricing page |
| `type` | `image` |  | `image` | image: a price per image generated |
<!-- /fields -->

### StepPriceData

<!-- fields:StepPriceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `price` | string | yes |  | Price per step/iteration |
| `description` | string |  |  | Human-readable description of the pricing model |
| `reference` | string |  |  | URL to upstream provider's pricing page |
| `type` | `step` |  | `step` | step: a price per step, such as a diffusion step |
<!-- /fields -->

### ConstantPriceData

<!-- fields:ConstantPriceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `price` | string | yes |  | Fixed price (positive for charge, negative for discount) |
| `description` | string |  |  | Human-readable description of the pricing model |
| `reference` | string |  |  | URL to upstream provider's pricing page |
| `type` | `constant` |  | `constant` | constant: a fixed amount, whatever the usage |
<!-- /fields -->

### RevenueSharePriceData

<!-- fields:RevenueSharePriceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `price` | string |  |  | Summary price for marketplace comparison and sorting. For simple pricing types this is the billing rate. For composite types (add, multiply, tiered, graduated) this is a seller-provided nominal value for marketplace display. |
| `description` | string |  |  | Human-readable description of the pricing model |
| `reference` | string |  |  | URL to upstream provider's pricing page |
| `type` | `revenue_share` |  | `revenue_share` | revenue_share: a percentage of what the customer is charged |
| `percentage` | string | yes |  | Percentage of customer charge that goes to the seller (0-100) |
<!-- /fields -->

### BaseCostPriceData

`base_cost` is the platform's cost of running a container channel's size for
the metered time. Bare, the customer pays exactly that cost; compose it with
`multiply` or `add` for a margin. When it stores the listing, the platform
writes the cost of a month of running into `price` (the dearest channel's,
when the leaf prices several), replacing what you wrote; each run is priced
from the size table as it is then. A container channel's `list_price` must
cover its cost (checked at upload).

```json
"list_price": { "type": "multiply", "factor": "1.2", "base": { "type": "base_cost" } }
```

<!-- fields:BaseCostPriceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `price` | string |  |  | Summary price for marketplace comparison and sorting. For simple pricing types this is the billing rate. For composite types (add, multiply, tiered, graduated) this is a seller-provided nominal value for marketplace display. |
| `description` | string |  |  | Human-readable description of the pricing model |
| `reference` | string |  |  | URL to upstream provider's pricing page |
| `type` | `base_cost` |  | `base_cost` | base_cost: what the platform pays to run the container channel's size |
<!-- /fields -->

## Composite prices

### AddPriceData

<!-- fields:AddPriceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `price` | string |  |  | Summary price for marketplace comparison and sorting. For simple pricing types this is the billing rate. For composite types (add, multiply, tiered, graduated) this is a seller-provided nominal value for marketplace display. |
| `description` | string |  |  | Human-readable description of the pricing model |
| `reference` | string |  |  | URL to upstream provider's pricing page |
| `type` | `add` |  | `add` | add: the sum of prices |
| `prices` | list of object | yes |  | List of pricing components to sum together |
<!-- /fields -->

### MultiplyPriceData

<!-- fields:MultiplyPriceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `price` | string |  |  | Summary price for marketplace comparison and sorting. For simple pricing types this is the billing rate. For composite types (add, multiply, tiered, graduated) this is a seller-provided nominal value for marketplace display. |
| `description` | string |  |  | Human-readable description of the pricing model |
| `reference` | string |  |  | URL to upstream provider's pricing page |
| `type` | `multiply` |  | `multiply` | multiply: base times factor |
| `factor` | string | yes |  | Multiplication factor (e.g., '0.70' for 70%) |
| `base` | object | yes |  | Base pricing to multiply |
<!-- /fields -->

### MaxPriceData

<!-- fields:MaxPriceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `price` | string |  |  | Summary price for marketplace comparison and sorting. For simple pricing types this is the billing rate. For composite types (add, multiply, tiered, graduated) this is a seller-provided nominal value for marketplace display. |
| `description` | string |  |  | Human-readable description of the pricing model |
| `reference` | string |  |  | URL to upstream provider's pricing page |
| `type` | `max` |  | `max` | max: the highest of the prices that apply |
| `prices` | list of object | yes |  | List of pricing components — the highest result is used |
<!-- /fields -->

### MinPriceData

<!-- fields:MinPriceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `price` | string |  |  | Summary price for marketplace comparison and sorting. For simple pricing types this is the billing rate. For composite types (add, multiply, tiered, graduated) this is a seller-provided nominal value for marketplace display. |
| `description` | string |  |  | Human-readable description of the pricing model |
| `reference` | string |  |  | URL to upstream provider's pricing page |
| `type` | `min` |  | `min` | min: the lowest of the prices that apply |
| `prices` | list of object | yes |  | List of pricing components — the lowest result is used |
<!-- /fields -->

### FirstPriceData

<!-- fields:FirstPriceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `price` | string |  |  | Summary price for marketplace comparison and sorting. For simple pricing types this is the billing rate. For composite types (add, multiply, tiered, graduated) this is a seller-provided nominal value for marketplace display. |
| `description` | string |  |  | Human-readable description of the pricing model |
| `reference` | string |  |  | URL to upstream provider's pricing page |
| `type` | `first` |  | `first` | first: the first of the prices that applies |
| `prices` | list of object | yes |  | List of pricing components — the first successful result is used |
<!-- /fields -->

### TieredPriceData

Every unit is priced at the rate of the tier the metric falls in.

<!-- fields:TieredPriceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `price` | string |  |  | Summary price for marketplace comparison and sorting. For simple pricing types this is the billing rate. For composite types (add, multiply, tiered, graduated) this is a seller-provided nominal value for marketplace display. |
| `description` | string |  |  | Human-readable description of the pricing model |
| `reference` | string |  |  | URL to upstream provider's pricing page |
| `type` | `tiered` |  | `tiered` | tiered: the tier that based_on falls in prices all of the usage |
| `based_on` | string | yes |  | Metric for tier selection: 'request_count', 'customer_charge', or UsageData field |
| `tiers` | list of [PriceTier](#pricetier) | yes |  | List of tiers, ordered by up_to (ascending). Last tier should have up_to=null. |
<!-- /fields -->

### PriceTier

<!-- fields:PriceTier -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `up_to` | integer | yes |  | Upper limit for this tier (None for unlimited) |
| `price` | object | yes |  | Price configuration for this tier |
<!-- /fields -->

### GraduatedPriceData

Each tier's units are priced at that tier's rate.

<!-- fields:GraduatedPriceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `price` | string |  |  | Summary price for marketplace comparison and sorting. For simple pricing types this is the billing rate. For composite types (add, multiply, tiered, graduated) this is a seller-provided nominal value for marketplace display. |
| `description` | string |  |  | Human-readable description of the pricing model |
| `reference` | string |  |  | URL to upstream provider's pricing page |
| `type` | `graduated` |  | `graduated` | graduated: each tier's units are charged at that tier's unit_price |
| `based_on` | string | yes |  | Metric for graduated calc: 'request_count', 'customer_charge', or UsageData field |
| `tiers` | list of [GraduatedTier](#graduatedtier) | yes |  | List of tiers, ordered by up_to (ascending). Last tier should have up_to=null. |
<!-- /fields -->

### GraduatedTier

<!-- fields:GraduatedTier -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `up_to` | integer | yes |  | Upper limit for this tier (None for unlimited) |
| `unit_price` | string | yes |  | Price per unit in this tier |
<!-- /fields -->

### ExprPriceData

<!-- fields:ExprPriceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `price` | string |  |  | Summary price for marketplace comparison and sorting. For simple pricing types this is the billing rate. For composite types (add, multiply, tiered, graduated) this is a seller-provided nominal value for marketplace display. |
| `description` | string |  |  | Human-readable description of the pricing model |
| `reference` | string |  |  | URL to upstream provider's pricing page |
| `type` | `expr` |  | `expr` | expr: an arithmetic expression over the usage |
| `expr` | string | yes |  | Arithmetic expression using usage metrics (e.g., 'input_tokens / 1000000 \* 2.5') |
<!-- /fields -->

## Prices per channel {#channel-based-pricing-channel}

### ChannelPriceData

A price per [channel](channels.md): `channels` maps a channel name to any
price, and `default` names the channel whose price applies when a request's
channel is unknown or unset. When you set no `price`, its summary is the
highest of its channels' prices
(core `models/pricing.py`, `_validate_default_and_price`).

```json
"list_price": {
    "type": "channel",
    "default": "managed",
    "channels": {
        "managed": {"type": "one_million_tokens", "input": "0.30", "output": "1.20"},
        "byok": {"type": "constant", "price": "0", "description": "Free ~ BYOK"}
    }
}
```

<!-- fields:ChannelPriceData -->
| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `price` | string |  |  | Summary price for marketplace comparison and sorting. For simple pricing types this is the billing rate. For composite types (add, multiply, tiered, graduated) this is a seller-provided nominal value for marketplace display. |
| `description` | string |  |  | Human-readable description of the pricing model |
| `reference` | string |  |  | URL to upstream provider's pricing page |
| `type` | `channel` |  | `channel` | channel: picks the price of the channel the request is routed through |
| `default` | string | yes |  | Channel name evaluated when the request's channel is unknown or unset. Must be one of the keys in `channels`. |
| `channels` | object of object | yes |  | Per-channel pricing keyed by channel name (e.g. 'managed', 'byok'). Each value is a nested pricing object of any type. |
<!-- /fields -->
