# Street Archive customers

[Back to the synthetic dataset index](../../README.md).

Standalone, editable JSON customer master records for **Street Archive**, the
fictional US accessible-premium fashion and beauty retailer. Every identity,
email address and telephone number is synthetic and safe for workshop use.

## Release and scope

- **Release:** 1.0.0; schema 1.0.0.
- **Reference time:** `2027-01-18T17:00:00Z` (aligned with the
  [sales dataset](../sales/README.md)).
- **Contents:** 100 fictional US customers (`80` registered accounts, `20` guest
  checkout profiles) across 20 US states and Washington, DC (`24` in `CA`, `22`
  in `NY`, `22` in `TX`, and `32` across 17 unassessed states and `DC`).
- **Boundaries:** no street addresses, postal codes, dates of birth, loyalty
  tiers, saved payment credentials, authentication secrets or refund histories.

## Files and relationships

| File | Shape and purpose |
| --- | --- |
| [manifest.json](manifest.json) | Dataset/schema versions, brand, `reference_time`, file names and record count. |
| [customers.json](customers.json) | Flat array of 100 customer records keyed by `customer_id`. |
| [schema.json](schema.json) | JSON Schema Draft 2020-12 definitions for `manifest.json` and `customers.json`. |

`customers.json` maps 1-to-1 to a relational `customers` table and is referenced
by `orders.customer_id` in the [sales dataset](../sales/README.md).

### Identifiers and fields

- `customer_id`: stable case-sensitive primary key (`SA-CUST-0001` ..
  `SA-CUST-0100`). Do not renumber or reuse IDs.
- `name`: fictional customer full name.
- `email`: unique lowercase address in the RFC 2606 reserved `.invalid` TLD
  (`@example.invalid`), ensuring messages can never route to a real inbox.
- `phone`: unique US number in the NANPA fictional `555-0100` .. `555-0199`
  range (`+1-AAA-555-01XX`).
- `city` and `state`: US city and 2-letter state or `DC` code. No street address
  or ZIP code is stored. Under the [refund-policy corpus](../../knowledge/refunds/README.md)
  (`SA-RET-LEG-001` v1.0), transaction jurisdiction depends on the order and
  channel facts rather than customer residence alone.
- `account_type`: `"registered"` or `"guest"`. Guest profiles represent checkout
  contact records without implying an authenticated self-service account.
- `created_at`: ISO-8601 UTC timestamp (`YYYY-MM-DDTHH:MM:SSZ`), at or before
  both `reference_time` and the customer's earliest order `placed_at`.

## Privacy and policy boundaries

All 100 customer profiles are fictional. Never replace synthetic records with
real personal data, real email domains, routable phone numbers, street addresses
or payment details. No loyalty program, VIP return window or customer risk score
is represented (`SA-RET-GDE-005` §06, `SA-RET-MAT-001` §09).

## Validation

Use a Draft 2020-12 validator with format checking enabled. Validate each file
against its matching definition in [schema.json](schema.json):
`#/$defs/manifest` or `#/$defs/customers`.

Also check cross-record invariants not enforced by JSON Schema alone:

- Unique `customer_id`, case-insensitive unique `email`, and unique `phone`.
- Every `email` uses `@example.invalid` and every `phone` uses `-555-01XX`.
- `created_at <= reference_time`, and `created_at <= orders.placed_at` for every
  linked order in [../sales/orders.json](../sales/orders.json).
- Accurate manifest count (`100`) and no duplicate JSON keys.
