---
name: cancellation-risk
description: Use for cancellation questions such as "how much business was cancelled in <month>" or "is cancellation a risk". Calls get_otb_summary twice (exclude_cancelled False and True) and judges the cancellation rate against 25% (high) and 40% (severe).
---

# Cancellation risk

## Steps
1. Call `get_otb_summary(stay_month, exclude_cancelled=False)` (Posted, cancelled included).
2. Call `get_otb_summary(stay_month)` (default: Posted, not cancelled).
3. Cancelled = first minus second, for reservations, room nights and total revenue.
   Cancellation rate = cancelled room nights / room nights including cancellations.

## Judgment
Benchmarks (booking-count rates; ours is room nights, so treat them as a guide): direct
bookings cancel about 10-18%, OTA bookings about 22-26%, and Booking.com about 50%; the
European average across channels was about 40% in 2018 (sources in docs/THRESHOLDS.md).
- **Rate under 10%:** low, in line with direct business. No action beyond monitoring.
- **Rate 10-25%:** normal for a hotel that sells through OTAs. Mention it; no change of policy.
- **Rate over 25%:** high, above typical OTA levels. Recommend shifting mix toward
  non-refundable or advance-purchase rates, taking deposits on long stays and on bookings made
  more than 60 days out (long lead times cancel far more often), and a modest overbooking
  allowance on nights that still sell out.
- **Rate over 40%:** severe, at the level of the worst channel averages. Lead the answer with
  it, and check whether one segment or one group drives it (use get_segment_mix on the default
  book to see who remains).
- One large group cancellation can dominate: if cancelled room nights come from very few
  reservations (cancelled reservations <= 2 but cancelled room nights > 20), say it is a
  one-off group loss, not a pattern.

## Caveats
Cancelled figures here are Posted rows only; provisional business is excluded both before and
after. Say "cancelled from the posted book".
