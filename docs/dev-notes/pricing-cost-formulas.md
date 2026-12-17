# Pricing cost formulas

Moved from the old Pricing page: how the backend computes a charge from each
price type. It has not been checked against the backend code; the price types
themselves are in the [Pricing reference](../reference/pricing.md).

## Cost formulas

The backend calculates costs using these formulas:

### Per-Request Pricing Types

| Pricing Type                   | Cost Formula                                                            |
| ------------------------------ | ----------------------------------------------------------------------- |
| `one_million_tokens` (separate) | (input_tokens × input + cached_input_tokens × cached_input + output_tokens × output) / 1,000,000 |
| `one_million_tokens` (unified)  | total_tokens × price / 1,000,000                                        |
| `one_thousand_tokens`          | Same as above with divisor 1,000                                        |
| `one_token`                    | Same as above with divisor 1                                            |
| `one_second` / `one_minute` / `one_hour` / `one_day` / `one_month` | usage (converted to pricing unit) × price |
| `one_byte` / `one_kilobyte` / `one_megabyte` / `one_gigabyte` | usage (converted to pricing unit) × price |
| `one_thousand` / `one_million` | usage (converted to pricing unit) × price                               |
| `image`                        | count × price                                                           |
| `step`                         | count × price                                                           |
| `constant`                     | amount (fixed value per request)                                        |

### Volume Pricing Types

| Pricing Type | Cost Formula                                                       |
| ------------ | ------------------------------------------------------------------ |
| `constant`   | amount (fixed value per billing period)                            |
| `add`        | sum(price.calculate_cost() for each price in prices)               |
| `multiply`   | base.calculate_cost() × factor                                     |
| `max`        | max(price.calculate_cost() for each applicable price)              |
| `min`        | min(price.calculate_cost() for each applicable price)              |
| `first`      | First price.calculate_cost() that succeeds                         |
| `tiered`     | Find tier where metric ≤ up_to, return tier.price.calculate_cost() |
| `graduated`  | Sum of (units_in_tier × unit_price) for each tier                  |

### Seller-Only Pricing Types

| Pricing Type    | Cost Formula                           |
| --------------- | -------------------------------------- |
| `revenue_share` | customer_charge × percentage / 100     |
| `expr`          | Evaluate expression with usage metrics |

---
