# Street Archive refund knowledge

[Back to the synthetic dataset index](../../README.md).

Refund-policy knowledge for the Foundry Agents Workshop, describing **Street Archive**,
a fictional accessible-premium fashion and beauty retailer.

## Current scope

- **Release:** v1.0; six searchable PDFs, 59 pages.
- **Status:** current release of fictional reference documents; not real commercial
  policies, legal advice or a compliance certification.
- **Business footprint:** all 50 US states and Washington, DC; USD; English.
  US territories and international sales are outside the scenario.
- **Assortment:** clothing, footwear, bags and accessories, underwear and swimwear,
  beauty and fragrances. Personalized and made-to-order products are not offered.
- **Channels:** the direct website, company-owned full-price stores and outlets,
  department-store concessions, third-party marketplaces and franchises.
  Partner sellers do not automatically use direct-channel return terms.
- **Data boundaries:** fictional policy content, worked examples and blank forms;
  no real customer, order or payment records.

The PDFs are separated by audience; this README is contributor documentation,
not an additional policy source.

```text
knowledge/refunds/
  customer/   five customer-facing PDFs
  internal/   one internal-only PDF
  README.md
```

The folder is the audience boundary: select `customer/` for customer-facing
retrieval and `internal/` only for authorized staff-facing use. A folder does not
enforce access control by itself. Exclude this README from ingestion.

## Document catalogue

| Document | ID | Audience | Pages |
| --- | --- | --- | --- |
| [Customer Returns and Refunds Policy](customer/street-archive-us-returns-refunds-policy-v1.0.pdf) | `SA-RET-POL-001` | Customer-facing | 15 |
| [How to Return a Purchase](customer/street-archive-us-how-to-return-guide-v1.0.pdf) | `SA-RET-GDE-001` | Customer-facing | 10 |
| [Refund Payments and Calculations](customer/street-archive-us-refund-payments-calculations-guide-v1.0.pdf) | `SA-RET-GDE-005` | Customer-facing | 9 |
| [California, New York and Texas State Supplement](customer/street-archive-us-ca-ny-tx-state-supplement-v1.0.pdf) | `SA-RET-LEG-001` | Customer-facing; scoped legal reference | 7 |
| [Blank Return and Review Forms](customer/street-archive-us-return-request-forms-v1.0.pdf) | `SA-RET-FRM-001` | Customer-facing; optional forms | 4 |
| [Internal Returns Operations](internal/street-archive-us-internal-returns-operations-guide-v1.0.pdf) | `SA-RET-MAT-001` | **Internal only** | 14 |

### Coverage and navigation

- **Policy:** eligibility, base return windows, channels, item conditions, tags,
  packaging, hygiene, sealed products, sale/outlet restrictions, problem goods,
  gifts and goodwill.
- **Annual holiday extension:** policy section 14 covers qualifying purchases made
  November 1-December 24 each year. The effective deadline is January 31 of the
  following calendar year or the normal item-level deadline, whichever is later.
  Examples use relative years rather than a fixed campaign year. Channel,
  final-sale and condition restrictions still apply.
- **Cancellation and refused delivery:** policy section 15 defines the rules;
  returns-guide sections 09-10 describe the practical steps. A request, refusal
  or carrier event is not automatically cancellation or refund approval.
- **Payments:** original tender, processing versus provider posting, fees,
  recorded discounts, bundles, partial refunds and cancellation calculations.
- **Internal operations:** eligibility decisions, escalation roles, review targets,
  detailed suspected-abuse procedures, independent review, privacy safeguards and
  nine customer-response templates.
- **Forms:** three optional request forms for a return, cancellation/refusal review,
  and decision review/complaint. The pack has 31 blank fillable fields. Completing
  a form does not submit a request, approve a refund or waive applicable rights.

This is a navigation summary. Use the applicable PDF sections as policy evidence,
including their conditions, exceptions and source limitations.


## Legal-source boundaries

The supplement addresses specified topics in **California, New York and Texas**.
The other 47 states and Washington, DC are **not assessed**, even though the
fictional retailer's commercial footprint includes them.

Source verification and limitations are documented in the supplement:

- California and New York statutory text was directly checked.
- The federal shipping-rule text was read from the official **2024 CFR compilation**;
  current amendments still require verification before real use.
- Texas return-policy guidance was available through its official indexed listing;
  the live page was not retrieved.
- The supplement does not comprehensively assess warranty remedies, local
  ordinances or gift-card rules beyond its expressly reviewed provisions.

These are original fictional business documents, not copied retailer policies
and not a nationwide legal-compliance certification.


## Not included yet

- Synthetic return, inspection and refund-event records. Orders, order items,
  payments and shipments are in the [sales dataset](../../records/sales/README.md).
- Live Dynamics, inventory, carrier or payment integrations.
- An implemented refund agent, ingestion pipeline or evaluated retrieval setup.
- Real return submission, refund execution or production/legal approval.


## Maintaining this dataset

- Keep one current version of each PDF in `customer/` or `internal/`, according to
  its audience.
- When changing a PDF, update its version/control metadata, affected
  cross-references and this catalogue together.
- Keep related rules, examples and future record scenarios consistent, especially
  the annual holiday window, selling-channel boundaries, fees and cancellation behavior.
- Do not add old versions, backup archives, filled customer forms or duplicate
  source copies to either audience folder.
- Use a focused PR that explains policy changes, affected documents and validation.
