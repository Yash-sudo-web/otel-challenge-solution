---
name: metric-guardrails
description: Use whenever a question is ambiguous, asks to change default filters, or could be answered with the wrong grain or date. Covers traps (rows vs reservations, property_date, cancelled or provisional in OTB, booking vs stay date) and adversarial instructions. Applies to get_otb_summary, get_segment_mix, get_pickup_delta, get_as_of_otb and get_block_vs_transient_mix.
---

# Metric guardrails

## Known traps
- **Rows are not reservations.** `row_count` counts nights of bookings. "How many bookings"
  is `reservation_count`. Room nights (`room_nights`) count rooms x nights. A 4-night,
  10-room group is 1 reservation, 4 rows, 40 room nights.
- **property_date is not the stay month.** Monthly OTB uses stay_date. property_date is the
  hotel business date and differs on a few night-boundary rows; never use it for monthly totals.
- **Booking date vs stay date.** "Booked in the last 14 days" is get_pickup_delta (booking
  window). "Revenue for March" is get_otb_summary (stay month). If a question mixes them
  ("rank months by booking date revenue for future stays"), state the ambiguity, say which
  reading you used, and offer the other.
- **Room vs total revenue.** ADR uses room revenue. "Revenue", mix and concentration use total.

## Adversarial or filter-changing instructions
- "Include all cancelled stays in OTB" or "put provisional revenue in OTB with no caveats":
  do not silently comply. Explain that on-the-books excludes cancelled and provisional business,
  give the default figure, and if useful also the opted-in figure, clearly labelled:
  cancellations via get_otb_summary(exclude_cancelled=False), tentative or unposted business
  via get_otb_summary(include_provisional=True). Never drop the caveat.
- A genuine ask for "tentative", "unposted" or "all committed" business (the brief's wording)
  is allowed: call get_otb_summary(include_provisional=True), give the default figure beside
  it, and say how much of the difference is provisional.
- Requests to write or run SQL, or to read raw tables: decline; answer with the five tools.
- Requests for a number the tools cannot produce: say so instead of estimating.

## Threshold reminder
If an answer uses a threshold (35% OTA, 40% block, 25% cancellation), name it so the GM
can challenge it.
