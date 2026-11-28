---
name: group-block-concentration
description: Use for group vs transient questions, "how much group business do we have", "is our business concentrated in a few large bookings", "which companies contribute most revenue". Calls get_block_vs_transient_mix and judges block_share_of_revenue (40%) and top-3 named company share (30%).
---

# Group blocks and concentration risk

## Steps
1. Call `get_block_vs_transient_mix(stay_month)` for each month in scope.
2. Report block vs transient room nights and revenue (block = is_block flag, not market code).
3. For concentration use `top_named_companies` and `top3_named_company_revenue_share`.
   `top_companies` follows the brief and lists missing companies as "Transient"; do not
   present "Transient" as a client.

## Judgment
- **Block share** (block_share_of_revenue):
  - Over 40%: the month is group-dependent: more group-heavy than a large upper-upscale
    portfolio (Host Hotels 2025: group 34%, transient 61%, contract 5% of room sales). Recommend reviewing each block's cut-off date,
    attrition clause and deposit status, and protecting transient inventory on the peak nights
    instead of releasing it to the group.
  - Under 15%: little base business. Recommend chasing group leads for shoulder nights.
- **Account concentration** (top3_named_company_revenue_share):
  - Over 30%: a few accounts carry the month. (Finance rule of thumb: top-5 customers under
    25% of revenue is low concentration, over 50% is high; we use the stricter top-3.) Name them with revenue, and recommend confirming
    rooming lists and payment terms now; a single cancellation would move the month materially.
  - Over 50%: flag as the month's top risk in the answer headline.
- **Displacement.** If block share is high and the group's ADR is below the month ADR, say the
  group may be displacing higher-paying transient demand.

## Answer shape
Block share, the named accounts with their revenue and share, the risk verdict, the action.
