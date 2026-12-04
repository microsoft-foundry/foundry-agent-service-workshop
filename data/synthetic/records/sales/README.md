# Street Archive sales orders, items, payments and shipments

[Back to the synthetic dataset index](../../README.md).

Standalone, editable JSON transaction records for **Street Archive**, linking
[customers](../customers/README.md) and the
[product catalog and stock](../inventory/README.md) across four flat tables that
support the workshop's **"Help me with my refund"** scenario.

## Release and scope

- **Release:** 1.0.0; schema 1.0.0.
- **Reference time:** `2027-01-18T17:00:00Z`. Treat this timestamp in
  [manifest.json](manifest.json) as "now" when evaluating return windows,
  annual holiday extensions, pre-shipment cancellations and shipping delays so
  scenarios remain deterministic regardless of the wall-clock date a lab runs.
- **Contents:** 280 orders, 515 order line items, 303 payment records and 179
  shipments (`October 1, 2026` through `January 18, 2027` UTC; USD).
- **Boundaries:** historical purchase, payment and delivery facts only. Return
  requests, inspections, cancellations/refund events and money-moving operations
  are not included here; `order_items.json` deliberately omits any precomputed
  `returnable` or `refund_eligible` field so eligibility must be reasoned from
  transaction facts and the [refund-policy PDFs](../../knowledge/refunds/README.md).

## Files and relationships

| File | Shape and purpose |
| --- | --- |
| [manifest.json](manifest.json) | Dataset/schema versions, brand, currency (`USD`), frozen `reference_time`, file names and record counts. |
| [orders.json](orders.json) | Flat array of 280 order headers (`SA-ORD-*`) with channel, seller, location, jurisdiction state and cent totals. |
| [order_items.json](order_items.json) | Flat array of 515 purchased line items (`SA-ITEM-*`) snapshotting unit/list prices, allocated discounts, tax and final-sale disclosure. |
| [payments.json](payments.json) | Flat array of 303 tender records (`SA-PAY-*`), including single-tender card, gift-card and split-tender orders. |
| [shipments.json](shipments.json) | Flat array of 179 parcel records (`SA-SHP-*`) for shipped orders, including processing, in-transit, delivered, refused and split shipments. |
| [schema.json](schema.json) | JSON Schema Draft 2020-12 definitions for `manifest.json` and the four data tables. |

```text
customers.customer_id <---- orders.customer_id
locations.location_id <---- orders.location_id (nullable for partner sellers)
                            orders.order_id <---- order_items.order_id ----> products / variants (product_id, variant_id, sku)
                            orders.order_id <---- payments.order_id
                            orders.order_id <---- shipments.order_id (order_item_ids[] -> order_items.order_item_id)
```

Each JSON data file is a flat array of objects designed to map cleanly to
relational tables without nested document hierarchies.

### Identifiers

- Order: `SA-ORD-0001` .. `SA-ORD-0280` (chronological by `placed_at`).
- Order item: `SA-ITEM-0001` .. `SA-ITEM-0515`.
- Payment: `SA-PAY-0001` .. `SA-PAY-0303`.
- Shipment: `SA-SHP-0001` .. `SA-SHP-0179`; tracking: `SA-TRK-000001` .. `SA-TRK-000167`.

### Order fields (`orders.json`)

- `channel` and `seller_name`:
  - `"direct_online"` (`165` orders): `seller_name: "Street Archive"`, fulfilled
    from `"SA-LOC-0001"` (Online Warehouse).
  - `"full_price_store"` (`60` orders): `seller_name: "Street Archive"`, in-person
    POS at `"SA-LOC-0002"` (`CA`), `"SA-LOC-0003"` (`NY`) or `"SA-LOC-0004"` (`TX`).
  - `"outlet"` (`31` orders): `seller_name: "Street Archive"`, in-person POS at
    `"SA-LOC-0005"` (`TX` Outlet; 14-calendar-day base return window).
  - Partner channels (`24` orders total — `12` `"marketplace"`, `6`
    `"department_store_concession"`, `6` `"franchise_store"`): `location_id` is
    `null` and `seller_name` identifies the fictional partner seller of record
    (`SA-RET-POL-001` §03).
- `state`: 2-letter US state or `DC` — delivery destination state for shipped
  orders (`direct_online`, `marketplace`) and store state for in-person POS
  orders (`full_price_store`, `outlet`, `department_store_concession`,
  `franchise_store`).
- `status`:
  - `"completed"` (`103`): in-person POS purchase completed at the register (no
    shipment record).
  - `"processing"` (`12`): shipped-channel order placed but not yet handed to a
    carrier (`shipments[].status == "processing"`).
  - `"shipped"` (`20`): handed to a carrier and not yet fully delivered
    (`in_transit`, `delivery_refused`, or a split shipment with one parcel still
    in transit).
  - `"delivered"` (`137`): all shipments for the order are `"delivered"`.
  - `"cancelled"` (`8`): pre-shipment cancelled order (no shipment record).
- `is_gift`: boolean (`35` gift orders) supporting gift-receipt verification and
  original-tender rules (`SA-RET-POL-001` §12, `SA-RET-GDE-005` §03).
- `promo_code`: applied promotional offer code (`"ARCHIVE15"`, `"WINTER20"`,
  `"HOLIDAY10"`, `"BUNDLE25"`, `"SPEND200"`) on `80` orders, or `null` when no
  promotional discount applies.

### Line-item fields (`order_items.json`) and cent-exact arithmetic

All monetary fields are integer USD cents:

- `list_price_cents`: snapshot of the variant's undiscounted unit reference
  price at purchase time.
- `unit_price_cents`: snapshot of the unit selling price before promotional
  allocation (`unit_price_cents <= list_price_cents`). A catalog sale markdown
  appears as `unit_price_cents < list_price_cents`.
- `discount_cents`: recorded promotional discount allocated to the line across
  `quantity` (`0` when `orders.promo_code` is `null`; strictly less than
  `quantity * unit_price_cents`). Paid line merchandise value is:
  ```text
  paid_merchandise_cents = (quantity * unit_price_cents) - discount_cents
  ```
- `tax_cents`: fictional recorded tax amount allocated to the line
  (`SA-RET-GDE-005` §04–05).
- `is_final_sale`: boolean purchase-time final-sale disclosure (`52` of `515`
  items). Neither `unit_price_cents < list_price_cents` nor `channel == "outlet"`
  implies `is_final_sale: true` (`SA-RET-POL-001` §08).

Order totals reconcile exactly with line items and payments:

```text
orders.subtotal_cents == sum(item.quantity * item.unit_price_cents)
orders.discount_cents == sum(item.discount_cents)
orders.tax_cents      == sum(item.tax_cents)
orders.total_cents    == orders.subtotal_cents - orders.discount_cents + orders.shipping_cents + orders.tax_cents
orders.total_cents    == sum(payment.amount_cents)
```

For company-owned locations (`SA-LOC-0001` .. `SA-LOC-0005`), every sold
`variant_id` has `assortment_status: "carried"` at that location in
[../inventory/stock.json](../inventory/stock.json).

### Payment fields (`payments.json`)

- `method`: `"card"` (`243` rows) or `"gift_card"` (`60` rows), including `23`
  split-tender orders paid with both a gift card and a payment card
  (`SA-RET-GDE-005` §03) and California gift-card slices at `$14.99` (`1499`)
  versus `$15.00` (`1500`) (`SA-RET-LEG-001` §04).
- `card_brand`: `"visa"`, `"mastercard"`, `"amex"` or `"discover"` for `"card"`,
  and `null` for `"gift_card"`.
- `last4`: fictional 4-digit suffix only (`^[0-9]{4}$`). No full card numbers,
  CVVs, tokens or account credentials exist.
- `status`: `"captured"` (`297`), `"authorized"` (`3`, unshipped processing
  orders) or `"voided"` (`3`, pre-shipment cancellations voided prior to
  capture; the remaining cancelled orders have `"captured"` payments to support
  5-business-day cancellation refund calculations in `SA-RET-GDE-005` §09).
- `processed_at`: ISO-8601 UTC timestamp (`orders.placed_at <= processed_at <= reference_time`).

### Shipment fields (`shipments.json`)

- Present for non-cancelled shipped-channel orders (`direct_online` and
  `marketplace`). In-person POS orders and pre-shipment `cancelled` orders have
  no shipment rows.
- `carrier` and `service`: fictional carriers (`"Northstar Parcel"`,
  `"MetroPost"`, `"Coastline Express"`) and `"standard"` or `"expedited"`
  service, with synthetic tracking numbers (`SA-TRK-*`, `null` while
  `"processing"`).
- `status`: `"delivered"` (`147`), `"in_transit"` (`15`), `"processing"` (`12`,
  including both recent orders from Jan 16–18, 2027 and 3 unshipped orders from
  early December 2026 exceeding 30 days for `16 CFR Part 435` shipping-delay
  scenarios in `SA-RET-LEG-001` §02) and `"delivery_refused"` (`5`, supporting
  return-to-sender review without automatic `$5.95` parcel-fee deduction in
  `SA-RET-POL-001` §15).
- `order_item_ids`: non-empty array of `SA-ITEM-*` IDs in that parcel. Across
  all shipments of a shipped order, `order_item_ids` forms an exact disjoint
  partition of that order's items (`10` multi-item orders use split shipments
  with separate tracking numbers and delivery dates).

## Policy scenario coverage at `2027-01-18T17:00:00Z`

- **Expired pre-holiday windows:** October 2026 orders (`SA-ORD-0001` ..
  `SA-ORD-0040`), including October 31 online orders delivered in November 2026
  that fall outside the Nov 1–Dec 24 purchase-date window (`SA-RET-POL-001` §14).
- **Active annual holiday extension:** Nov 1–Dec 24, 2026 owned-channel online,
  full-price store and outlet purchases extended through **January 31, 2027**,
  plus late-December online orders delivered in January 2027 whose normal
  `delivered_at + 30 days` deadline in February 2027 is later than January 31.
- **Post-holiday windows:** Dec 26, 2026–Jan 2, 2027 outlet purchases whose
  14-day window has already expired by January 18, alongside active January 2027
  outlet, store and online purchases across all 8 product categories.

## Validation

Use a Draft 2020-12 validator with format checking enabled. Validate each file
against its matching definition in [schema.json](schema.json):
`#/$defs/manifest`, `#/$defs/orders`, `#/$defs/order_items`, `#/$defs/payments`
or `#/$defs/shipments`.

Also verify cross-record invariants:

- Unique primary keys across `orders`, `order_items`, `payments` and `shipments`,
  unique non-null `tracking_number` values, and no duplicate JSON keys.
- Valid foreign keys to [../customers/customers.json](../customers/customers.json)
  (`customer_id`) and [../inventory/](../inventory/README.md) (`location_id`,
  `product_id`, `variant_id`, `sku`), with `assortment_status == "carried"` for
  every item sold through `SA-LOC-0001` .. `SA-LOC-0005`.
- Exact cent equations across `order_items`, `orders` and `payments`.
- Disjoint, complete partitioning of `order_item_ids` across shipments for every
  non-cancelled shipped order, and zero shipments for POS and `cancelled` orders.
- Chronological ordering: `customer.created_at <= order.placed_at <= payment.processed_at <= reference_time`
  and `order.placed_at <= shipment.shipped_at < shipment.delivered_at <= reference_time`
  where present.
