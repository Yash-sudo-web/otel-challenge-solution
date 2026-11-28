---
name: pickup-pace
description: Use for booking pace or pickup questions such as "what changed in the last 7 days", "what did we book recently for future stays". Calls get_pickup_delta (booking window on create_datetime) and get_otb_summary to size pickup against the book.
---

# Pickup and pace

## Steps
1. Turn the question into `get_pickup_delta(booking_window_days, future_stay_from)`.
   "Last 7 days" -> 7. "Future stays" -> today's date unless the GM names a month.
   The window is on booking date (create_datetime, London midnight), not on stay date.
2. For the months that pickup lands in, call `get_otb_summary` to know the size of the book.
3. Report new reservations, new room nights, new total revenue and the top segments.

## Judgment
- **Pickup share.** pickup room nights / month OTB room nights. The 20% and 5% triggers are
  house rules: published pace guidance gives no numeric cut-offs (docs/THRESHOLDS.md).
  - Over 20% in 7 days for a month within 60 days: demand is accelerating. Recommend raising BAR
    by a step and closing the lowest discounted rates.
  - Under 5% in 7 days for a month within 30 days: the month is stalling. Recommend a short
    direct-channel promotion and a check of OTA rate parity.
- **Segment concentration of pickup.** If one segment is more than 50% of pickup revenue, say
  so: the pace depends on one source. If that segment is OTA, recommend pushing direct booking
  incentives because OTA business carries commission.
- **Group spikes.** One group can make pickup look strong. If a single block booking is over
  40% of pickup room nights, report pickup with and without it.
- Pickup is net of cancellations (base view); if the GM asks for gross bookings, say the tool
  reports net.

## Answer shape
"In the last 7 days we picked up X reservations (Y room nights, Z revenue) for stays from D",
the main source, whether that is healthy, one action.
