# Street Archive product catalog and stock

[Back to the synthetic dataset index](../../README.md).

Standalone, editable JSON master records for **Street Archive**, the fictional US
accessible-premium fashion and beauty retailer. No application, API, database,
cloud account or existing lab integration is required to read or edit the files.

## Release and scope

- **Release:** 1.1.0; schema 1.1.0.
- **Contents:** 100 product styles, 412 sellable variants, five fictional owned
  locations, 2,060 variant/location stock balances and 100 synthetic product images.
- **Market:** US; USD; English. Reference prices exclude tax.
- **Ownership:** Street Archive owns every listed location and stock balance.
  Partner sellers and partner-owned stock are not represented.
- **Boundaries:** no customers, orders, payments, shipments, cancellations,
  returns, refunds, transaction scenarios or money-moving operations.

The **catalog** describes what is sold; **stock** describes how many selling units
are held at each location. A product style can have several sellable variants,
such as different colors/sizes, shades or fragrance volumes. The assortment and
size/shade ranges are a workshop sample, not a complete commercial assortment.

| Category | Styles | Variants |
| --- | ---: | ---: |
| Clothing | 32 | 192 |
| Footwear | 10 | 50 |
| Bags | 12 | 36 |
| Accessories | 14 | 28 |
| Underwear | 8 | 32 |
| Swimwear | 8 | 32 |
| Beauty | 10 | 30 |
| Fragrance | 6 | 12 |
| **Total** | **100** | **412** |

Descriptions, category-appropriate materials, care details, components,
packaging protection, beauty net contents, variant attributes and varied prices
make the catalog useful beyond identifier-only lookups. All are fictional
product specifications, not claims about real merchandise.

## Files and relationships

| File | Shape and purpose |
| --- | --- |
| [manifest.json](manifest.json) | Dataset/schema versions, brand, currency, price basis, file names and record counts. |
| [products.json](products.json) | Array of product styles, each containing its sellable `variants`. |
| [locations.json](locations.json) | Array containing one online warehouse, three full-price stores and one outlet; states and IANA time zones, without addresses. |
| [stock.json](stock.json) | Array of balances referencing `variant_id` and `location_id`. |
| [schema.json](schema.json) | JSON Schema Draft 2020-12 definitions for the four data files. |
| [images/](images/) | One generated WebP illustration per product style, linked from its product record. |

```text
product
  variants[] ---- variant_id ---- stock balance ---- location_id ---- location
```

The variant's parent product is determined by nesting. A relational export can
add that parent's `product_id` to each flattened variant row; it need not be
duplicated in the canonical JSON.

### Identifiers

- Product: `SA-PROD-0001`; variant: `SA-VAR-0001`.
- Location: `SA-LOC-0001`; stock balance: `SA-STK-000001`.
- SKU: a unique, human-readable business code, such as `SA-0001-INK-S`.

IDs and SKUs are stable, case-sensitive identifiers. Do not renumber or reuse
them, derive relationships by parsing a SKU, or use names/array positions as
keys. Display names can change without changing identity. SKUs must also remain
unique when compared case-insensitively for future search/import consumers.
Each `(variant_id, location_id)` pair has exactly one balance.

### Product images

Each current product has one AI-generated packshot illustrating its first
listed variant. Images use a warm off-white background and a consistent
unbranded retail style. They are square, 1,254 pixels per side, compressed as
WebP; the complete image set is approximately 7.7 MB.

This release does not record the image-generation tool or model, prompts, or
applicable usage terms. Confirm and document the actual provenance and rights
before external distribution; AI-generated or committed assets are not
automatically free of licensing restrictions.

The optional product `image` object contains:

- `path`: local asset path relative to this dataset directory, for example
  `images/SA-PROD-0001.webp`. It is not a hosted URL.
- `variant_id`: the represented variant, which must belong to that product.
- `alt_text`: an accessible description naming the product and represented
  variant attributes, and identifying it as a synthetic illustration.

An image does not represent every color, shade or volume in the style.
Packaging shapes, finishes and other unspecified visual details are illustrative
design choices, not additional product specifications. Some beauty products are
shown with a cap removed or a clear lid to reveal the shade. These are catalog
illustrations, not evidence that a purchased or returned item was opened, sealed,
complete, faulty or eligible for a refund. The structured records and policy
evidence remain the sources for those questions.

Consumers that only need records can ignore `image`; new products can omit it
until an illustration is available. If an illustrated variant is removed or
changed, update or remove its image reference and alternative text together.
When deleting a product, remove an unreferenced asset as well.

For a future database or API, preserve the association and alternative text and
copy/upload the assets separately. Resolve paths from a controlled asset root;
do not embed the image bytes in the product JSON. No image hosting or live image
generation service is required to use the saved files.

### Catalog fields

- `category` and `subcategory` classify the style.
- `unit_of_measure` describes what one stock unit represents. `each` means one
  individual sellable item, such as one T-shirt or one bottle; `pair` means a
  complete pair. One stock unit of footwear, gloves or the hoop-earring product
  means one complete pair, not one individual piece.
- `material_composition` describes only its named component, such as the shell
  or shoe upper. Its material percentages total 100; it is not a declaration
  of every lining, fastening or component in the assembled product.
- `protection` describes the fictional product as sold: hangtag, hygiene
  protection or tamper-evident seal. It does not report any returned item's
  actual condition.
- `supplied_components` lists additional supplied parts, excluding the main
  product, the separately described protection and disposable transit wrapping.
- Beauty `net_content` is expressed in `g` or `ml`. Fragrance volume varies by
  SKU and is therefore in `variants[].attributes.volume_ml`.
- Variant `attributes` use category-appropriate keys. `size` is interpreted
  together with `size_system`; footwear explicitly distinguishes US sizing
  systems. Products without a size option do not invent a size value.
- `list_price_cents` is the reference undiscounted merchandise price;
  `price_cents` is the current reference merchandise price. Both are positive
  integer USD cents, and current price cannot exceed list price.

Prices are not a location-specific offer, a tax calculation, a historical paid
amount or a final-sale disclosure. A lower price does not establish final sale.
There is deliberately no universal `returnable` field.

### Stock fields

- `assortment_status: carried` means the SKU is part of that location's product
  range, even if it currently has no available units.
- `assortment_status: not_carried` means the location does not stock that SKU
  as part of its product range; all three quantities must be zero. This differs
  from a carried SKU that is temporarily out of stock.
- `on_hand` counts units physically held, including reserved and non-sellable
  units.
- `reserved` counts held units already set aside.
- `non_sellable` counts held units excluded from sale, such as quarantined units.
  This bucket and `reserved` are disjoint.

Compute availability; do not maintain a second editable total:

```text
quantity_available = on_hand - reserved - non_sellable
```

All quantities are nonnegative integers, and `reserved + non_sellable` cannot
exceed `on_hand`. Invalid data is an error, not a reason to clamp the result.
The sample includes positive stock, low quantities, carried SKUs with no stock,
fully reserved units, non-sellable-only units and locations that do not carry a
SKU. Outlet assortment is selective rather than a copy of the full-price stores.

Every variant has one balance at every listed location. A missing pair is
incomplete data, not an implied zero. An unknown SKU, a known SKU with no
available units, a location not carrying it and a failed lookup are distinct
conditions for a future consumer to preserve. Only aggregate locations explicitly
chosen for the requested purpose; never assume all locations can fulfill an
online order. Availability does not promise a reservation or exchange.

## Reading, editing and future exposure

Use any JSON reader or editor. Resolve currency from the manifest, find the
product/variant, and join balances and locations by their IDs.
No service runs behind these files: create/read/update/delete means editing
the dataset, not calling an implemented API.

For a coherent edit:

1. **Create:** assign new IDs and unique SKUs; add category-appropriate variants
   and one balance per location. Use explicit `not_carried` zero balances where
   appropriate.
2. **Update:** preserve identity, edit descriptive/price/stock fields and keep
   all arithmetic valid. Do not store a derived availability total.
3. **Delete:** remove a variant and its balances together. Remove a product if
   its final variant is deleted; remove a location's balances when deleting it.
   Once future transaction records reference these IDs, preserve history and
   introduce an explicit archival design rather than deleting referenced facts.
4. Update manifest counts and the dataset version.
5. Validate the appropriate schema definition and the cross-record checks below
   before publishing the complete dataset. Breaking field/meaning changes
   require a schema version change as well.

A future service can expose reads and persistent writes over this same model.
It must validate writes, preserve references and avoid partially saving the
related files; a database may become a better persistence layer at that point.
Authentication, authorization and concurrent-write handling belong to that
service, not this dataset. No API contract or framework is selected here.

There is one authored JSON representation, no parallel CSV copies and no
committed generator tooling. The checked-in files provide repeatable workshop
inputs; automatic regeneration is not part of this release. In particular, the
images are generated assets that cannot be recreated identically, so treat the
committed files as the canonical set.

## Policy and privacy boundaries

The assortment and product facts are aligned with the
[refund-policy corpus](../../knowledge/refunds/README.md), especially
SA-RET-POL-001 v1.0 sections 03-08. The PDFs remain the policy evidence; this
README and the JSON are not additional return-policy sources.

Location type does not establish authorization to receive a particular return.
Product protection is not inspection evidence. Current prices, sale markdowns
and stock do not determine historical eligibility, fees, remedies or approval.
No return windows, holiday deadlines, processing clocks or monetary actions are
implemented in this master dataset.

All names and specifications are fictional. Locations have descriptive names
and states/time zones only: no real addresses, store contacts, opening
hours or live services. There are no personal identities, customer contact
details, payment credentials or carrier references. Product images are
AI-generated synthetic illustrations stored locally; they are not photographs
of real merchandise and contain no embedded image metadata. Do not replace these
records with real customer or payment data.

## Validation

Use a Draft 2020-12 validator with format checking enabled. Validate each file
against its matching definition in [schema.json](schema.json):
`#/$defs/manifest`, `#/$defs/products`, `#/$defs/locations` or `#/$defs/stock`.
The root schema accepts any of those four document kinds; the matching
definition also checks that a file contains the intended kind.

JSON Schema does **not** enforce every cross-record invariant. Also check:

- Unique product, variant, location and inventory IDs; unique product names and
  case-insensitive SKUs; no duplicate variant-option combinations within a style.
- Every stock reference exists; every variant/location pair appears exactly once.
- Quantity arithmetic, explicit zero balances for `not_carried`, and no
  fractional selling units.
- Positive integer-cent prices, current price no higher than list price, and
  named-component material percentages totaling 100.
- Category-appropriate variant attributes, protection and product details.
- Accurate manifest counts, valid location time zones and declared files present.
- Image paths present and unique, decodable WebP files, represented variants
  belonging to their product and nonempty alternative text. Check the image
  count against the manifest; do not infer file existence from JSON Schema alone.
- No duplicate JSON keys, unintended personal data or unsupported policy fields.

Release validation also exercised valid in-memory create/update/delete edits and
adding a location, plus rejection of broken references, duplicate keys/IDs,
incomplete balances, invalid amounts and overallocated stock.

The image release was checked for file integrity, unique asset mappings and
unchanged non-image records, and reviewed in contact sheets for general product
type and color. Generated details are illustrative, not a certified visual
match to every material, closure or packaging specification.
