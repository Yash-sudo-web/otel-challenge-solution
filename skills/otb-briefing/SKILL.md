---
name: otb-briefing
description: Use for "what's on the books for <month>", revenue or room nights by month, ADR or "which room type has the highest ADR". Calls get_otb_summary for the month and for the same month last year (STLY) and judges pace against STLY.
---

# On-the-books briefing

## Steps
1. Call `get_otb_summary(stay_month)` for each month asked about (default filters: Posted, not cancelled).
2. Call `get_otb_summary` for the same month one year earlier (STLY), e.g. 2027-03 -> 2026-03.
3. Report reservations, room nights, total revenue and ADR. Name each grain: "26 reservations
   (79 room nights)", never "79 bookings".
4. For room-type questions use `by_room_type`; ADR there is room revenue / room nights.

## Judgment
- **Pace vs STLY.** Compare room nights and total revenue with STLY. The 10% band is a
  house rule: no published benchmark sets one (docs/THRESHOLDS.md).
  - More than 10% ahead: demand is strong. Recommend holding or raising BAR and not opening
    discounted rates; consider minimum length of stay on peak nights.
  - Within +-10%: on pace. Recommend holding rates and watching pickup weekly.
  - More than 10% behind: soft month. Recommend a targeted promotion on direct channels and a
    review of group leads before cutting public rates.
- **Rate vs volume.** If room nights are ahead of STLY but ADR is more than 5% below STLY ADR,
  growth is being bought with discounts: flag it and recommend tightening discounted rate plans.
- **Room types.** If one room type's ADR is under 90% of the month ADR while it carries over 50%
  of room nights, recommend upsell offers into the higher room types.
- If STLY returns zero rows, say there is no comparable last-year data rather than inventing a
  comparison.

## Answer shape
Headline number, the driver, the comparison with STLY, one recommendation, and the basis
(Posted, not cancelled, stay month).
