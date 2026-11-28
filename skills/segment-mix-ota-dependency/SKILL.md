---
name: segment-mix-ota-dependency
description: Use for segment mix, "which segments drive <month>", "are we too dependent on OTA", channel or macro-group share questions. Calls get_segment_mix per month and judges OTA share_of_revenue against a 35% threshold.
---

# Segment mix and OTA dependency

## Steps
1. Call `get_segment_mix(stay_month)` for each month in scope (no macro_group filter, so shares
   are of the whole month). Use the macro_group filter only when the GM asks about one group,
   and then say the shares are within that group.
2. Read `share_of_revenue` (total revenue) for dependency; quote `share_of_room_nights` too.
3. Macro groups are effective on the stay date (PROM is Leisure Group from 2025-06-01).

## Judgment
- **OTA dependency** (market_code OTA, share_of_revenue):
  - Over 35%: too dependent: above the European average of about 30% of overnights via
    OTAs (HOTREC 2023, docs/THRESHOLDS.md). Commission typically costs 15-25% of that revenue
    (Booking.com 10-25%, OTAs overall 15-30%). Recommend:
    check rate parity, push brand-site offers (member rate, breakfast included), and close OTA
    availability on peak dates where direct demand is strong.
  - 25-35%: watch, around the European average. Recommend direct-channel campaigns before the month gets close.
  - Under 25%: healthy. Do not cut OTA blindly; it fills need periods.
- **Single-segment reliance.** If any one segment is over 40% of revenue, name it as the month's
  main exposure.
- **Retail vs group balance.** If MICE plus Leisure Group are over 50% of revenue, the month
  depends on groups: hand over to the group-block-concentration skill.
- Always compare at least two months when the question is general ("are we too dependent"),
  and say which month is worst.

## Answer shape
OTA share with the denominator ("28% of January's 16,371 total revenue"), the verdict against
the threshold, the months that breach it, and the action.
