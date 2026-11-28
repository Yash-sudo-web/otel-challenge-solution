---
name: point-in-time-otb
description: Use when the GM asks how the books looked at a past date, e.g. "what did February look like on 1 October" or "how much have we picked up since last month". Calls get_as_of_otb (requires human approval) and get_otb_summary for today, then judges pickup since the snapshot.
---

# Point-in-time on the books

## Steps
1. Confirm the snapshot instant and convert it to UTC ISO (e.g. 1 October -> 2026-10-01T00:00:00Z).
2. Call `get_as_of_otb(stay_month, as_of_utc)`. This tool pauses for the GM's approval:
   it rebuilds the past book, is expensive, and its numbers look like today's.
   If the GM rejects, answer from today's book only and say no snapshot was taken.
3. Call `get_otb_summary(stay_month)` for today.
4. Pickup since the snapshot = today minus snapshot (room nights, revenue, reservations).

## Judgment
- Pickup since snapshot under 10% of today's room nights for a month within 45 days: the month
  stalled after the snapshot. Recommend a direct promotion and a review of rate positioning.
- Pickup over 30%: strong late demand. Recommend holding rates and closing discounts.
- If the snapshot is HIGHER than today, business was lost: cancellations after the snapshot
  outweighed new bookings. Say so, and check cancellations with the cancellation-risk skill.

## Guardrail
Always label snapshot numbers with their date ("as of 1 Oct"). Never present them as current.
