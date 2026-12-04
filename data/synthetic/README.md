# Synthetic datasets

Shared synthetic datasets for the Foundry Agents Workshop. This page is the
dataset index; each available dataset has its own guide covering its files,
scope, interpretation and limitations.

## Available datasets

| Dataset | Type | Status |
| --- | --- | --- |
| [Street Archive refund policies](knowledge/refunds/README.md) | Knowledge documents (PDF) | Available; see the dataset guide for the current release |
| [Street Archive product catalog and stock](records/inventory/README.md) | Editable master records (JSON) and synthetic images (WebP) | Available; standalone product/variant catalog, fictional locations, reusable sample stock balances and one illustration per product style |
| [Street Archive customers](records/customers/README.md) | Editable master records (JSON) | Available; 100 fictional US registered and guest customer profiles across 20 states and Washington, DC |
| [Street Archive sales](records/sales/README.md) | Editable transaction records (JSON) | Available; 280 orders, 515 order items, 303 payments and 179 shipments anchored to a frozen `reference_time` |

Return, inspection and refund case records are not included yet.

## Using the datasets

The record datasets are standalone, editable JSON and need no database or live
service.

These records can also seed PostgreSQL, Azure SQL, Dynamics/Dataverse, Cosmos DB
or another backend through target-specific mappings and loaders. See the
[record dataset guide](records/README.md) for usage and each dataset's own guide
for its detailed contract.

## Organization

- **Knowledge datasets** contain documents an agent can retrieve as evidence,
  such as the refund-policy corpus under `knowledge/`. Where audiences differ,
  documents are separated into subfolders such as `customer/` and `internal/`.
- **[Record datasets](records/README.md)** contain structured business facts
  under `records/`, including the product catalog and stock, customers and sales
  transactions, with each domain organized as a separate dataset.
- Each meaningful dataset has its own README beside its files.
