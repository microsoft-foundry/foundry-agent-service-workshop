# Synthetic record datasets

[Back to the synthetic dataset index](../README.md).

Structured business facts for Street Archive, the fictional retailer used in the
Foundry Agents Workshop. These records are separate from the
[refund-policy knowledge](../knowledge/refunds/README.md): records describe
products and business state; the policy PDFs explain the rules.

## Available records

| Dataset | Contents | Guide |
| --- | --- | --- |
| Product catalog and stock | Product styles, sellable variants/SKUs, reference prices, fictional owned locations, stock balances and linked synthetic illustrations | [Inventory dataset](inventory/README.md) |
| Customers | 100 fictional US registered and guest customer profiles with safe `@example.invalid` emails, NANPA `555-01XX` phones and city/state metadata | [Customers dataset](customers/README.md) |
| Sales | 280 orders, 515 line items, 303 payments and 179 shipments across direct, store, outlet and partner channels anchored to `reference_time` (`2027-01-18T17:00:00Z`) | [Sales dataset](sales/README.md) |

Return requests, inspections and refund records are not included yet. No live
services or financial operations are enabled.

Each dataset guide owns its field definitions, counts and validation
rules. Add one guide per additional real dataset; do not treat an
empty folder as an available dataset.

## Using the JSON

The JSON files are the canonical, editable source data, independent of a
particular database or application.

- Use the dataset manifest to discover its files, versions, currency and counts.
- Preserve stable identifiers and relationships when creating, updating or
  deleting records.
- Validate structure against the JSON Schema and check the cross-record rules
  in the dataset guide. JSON Schema is a validation contract, not a database
  schema or an automatic validator.
- Prices and quantities are fictional sample values, not live data.

Editing JSON provides local create/read/update/delete possibilities. It does not
provide an API, concurrent-write protection or an automatically synchronized
database.

## Loading another system

The records can seed PostgreSQL, Azure SQL, Dynamics/Dataverse, Cosmos DB or
another backend. They are **source data, not ready-made import packages**.
Each target needs its own schema or application configuration and loader.

## Extending the records

Keep dataset-specific detail beside the data and add new datasets to the
[synthetic dataset index](../README.md). Preserve existing IDs when linking
future transactions to products and locations; historical transaction facts
must not be reconstructed from a mutable catalog. Date-dependent transaction
scenarios should define their own clock without adding a date dependency to
the master product and location records.
