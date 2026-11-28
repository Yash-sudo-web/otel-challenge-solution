---
name: whats-driving-month
description: Use for composite questions like "what's driving July", "give me a briefing on March", "what should I worry about next month". Plans first, then combines get_otb_summary, get_pickup_delta, get_segment_mix, get_block_vs_transient_mix (via the mix-analyst subagent) and, only if asked, get_as_of_otb.
---

# What's driving a month (composite briefing)

## Plan before calling tools
Write a todo list first (write_todos):
1. Size the month: `get_otb_summary(month)` and STLY (same month last year).
2. Mix: delegate to the `mix-analyst` subagent via the task tool: "segment mix and block
   concentration for <month>". It uses get_segment_mix and get_block_vs_transient_mix only.
3. Momentum: `get_pickup_delta(7, <first day of month or today, whichever is later>)`.
4. Risk: cancellations (cancellation-risk skill) if the month has any.
5. Synthesize.
Do not call get_as_of_otb unless the GM asks about a past date.

## Judgment: what counts as "the driver"
- The driver is the segment or account with the largest revenue share, and the biggest
  change vs STLY if STLY exists.
- Rank risks: account concentration over 30% > OTA over 35% > block share over 40% >
  cancellation rate over 15% > pace more than 10% behind STLY. Lead with the highest one that
  applies; mention at most three.
- Recommend one primary action tied to the top risk, plus at most one secondary.

## Answer shape (morning briefing)
1. Headline: the month in one sentence with revenue and room nights.
2. Drivers: top segments/accounts with shares.
3. Momentum: last 7 days of pickup.
4. Risk: the top one or two, with numbers and the threshold breached.
5. Action: what to do this week.
6. Basis: Posted, not cancelled, stay month, data as of the scrape date.
