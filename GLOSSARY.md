# Foundry Agents Workshop

Shared language for the workshop learning experience and the assistant learners
build.

## Language

**Workshop site**:
The learner-facing presentation of the workshop's learning path and teaching
materials. It is not the shopping assistant's chat experience.
_Avoid_: Workshop app

**Shopping assistant**:
The application learners build across the workshop to help a customer with a
refund request.

**Policy evidence**:
Return-policy passages that support the shopping assistant's refund guidance.
Evidence does not authorize a return or refund action.

**Refund-guidance skill**:
Reusable instructions for organizing order facts, policy evidence, missing
information, and a safe next step into refund guidance. It neither defines the
policy nor approves or executes a refund.

**Inventory lookup**:
Read-only discovery of synthetic products and their stock availability.
A lookup does not reserve stock, commit a purchase, approve a return, or issue a refund.

**Stock availability**:
The units available at one explicitly identified location after reserved and
non-sellable units are excluded from on-hand stock; not a reservation or fulfillment promise.

**Product illustration**:
A catalog picture of one variant of a product style. It does not show every
color, size, or shade, and it is not evidence of a returned item's condition.
_Avoid_: Product photo

**Order facts**:
Historical purchase and delivery information, distinct from current catalog prices
and from a decision about return eligibility.

**Scenario reference time**:
The fixed instant treated as "now" for date-sensitive synthetic examples, independent
of the date the learner runs the workshop.

**Core lab**:
A required stage in the workshop's sequential learning path.
_Avoid_: Camp

**Optional extension**:
Additional learning outside the required core path; completing it is not required
to finish the core workshop.
_Avoid_: Required extension

**Preview lesson**:
A workshop lesson with synthesized teaching content for reviewing the site's
layout and presentation, not a validated runnable exercise.
_Avoid_: Completed lab, validated lab
