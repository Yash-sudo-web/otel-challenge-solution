---
name: cancellation-risk
description: Use for cancellation questions such as "how much business was cancelled in <month>" or "is cancellation a risk". Calls get_otb_summary twice (exclude_cancelled False and True) and judges the cancellation rate against 15%.
---

# Cancellation risk

## Steps
1. Call `get_otb_summary(stay_month, exclude_cancelled=False)` (Posted, cancelled included).
2. Call `get_otb_summary(stay_month)` (default: Posted, not cancelled).
3. Cancelled = first minus second, for reservations, room nights and total revenue.
   Cancellation rate = cancelled room nights / room nights including cancellations.

## Judgment
- **Rate over 15%:** high. Recommend shifting mix toward non-refundable or advance-purchase
  rates, taking deposits on long stays, and adding a modest overbooking allowance on nights
  that still sell out.
- **Rate over 25%:** severe. Lead the answer with it, and check whether one segment or one
  group drives it (use get_segment_mix on the default book to see who remains).
- **Rate under 5%:** low. Policies are working; no action beyond monitoring.
- One large group cancellation can dominate: if cancelled room nights come from very few
  reservations (cancelled reservations <= 2 but cancelled room nights > 20), say it is a
  one-off group loss, not a pattern.

## Caveats
Cancelled figures here are Posted rows only; provisional business is excluded both before and
after. Say "cancelled from the posted book".
