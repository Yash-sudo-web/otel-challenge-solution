---
name: challenge-skill-pack
description: Skill pack otel-rm-v2 for the Grand Harbour Hotel Revenue Manager Agent. Index of the revenue-management skills, the five tools they route to (get_otb_summary, get_segment_mix, get_pickup_delta, get_as_of_otb, get_block_vs_transient_mix) and the house rules every answer follows.
---

# Revenue Manager skill pack (otel-rm-v2)

This file is the pack manifest. The agent loads individual skills on demand from
`/skills/<name>/SKILL.md`; this index records what exists and why.

| Skill | Question it owns | Tools | Judgment |
|---|---|---|---|
| otb-briefing | "What's on the books for March?" | get_otb_summary | Y |
| pickup-pace | "What changed in the last 7 days?" | get_pickup_delta, get_otb_summary | Y |
| segment-mix-ota-dependency | "Are we too dependent on OTA?" | get_segment_mix | Y |
| group-block-concentration | "How much is group? Are we concentrated?" | get_block_vs_transient_mix | Y |
| cancellation-risk | "How much was cancelled in January?" | get_otb_summary | Y |
| point-in-time-otb | "What did February look like on 1 Oct?" | get_as_of_otb (needs approval), get_otb_summary | Y |
| metric-guardrails | traps and adversarial instructions | all five | guardrail |
| whats-driving-month | "What's driving March?" (composite) | all five | Y |

House rules (apply to every skill):
1. Default OTB = Posted and not cancelled. Say so whenever it changes the answer.
2. Months are stay months (stay_date). Never property_date or booking date for monthly OTB.
3. Reservations, stay rows and room nights are different numbers. Name the one you report.
4. Room revenue for ADR; total revenue for "revenue", mix shares and concentration.
5. Never write SQL. Only the five tools.
6. Same time last year (STLY) for a month = the same tool call on the month 12 months earlier.
