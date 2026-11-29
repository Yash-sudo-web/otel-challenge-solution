# ATTESTATION.md (Phase 0)

Copy this file to your solution repository as `ATTESTATION.md` and fill it in
before starting Phase 1. Keep answers concise — a few sentences per prompt.

---

## Candidate

- Name: Yash
- Repository URL: https://github.com/Yash-sudo-web/otel-challenge-solution
- Date: 29/11/2026

---

## Comprehension prompts

### 1. Fact-table grain

In one sentence, what is the grain of `reservations_hackathon`?

> Your answer: one row per reservation per stay night (reservation_id × stay_date)

### 2. Revenue columns

Name the two revenue columns and when to use each.

> Your answer: daily_room_revenue_before_tax for room revenue and ADR. daily_total_revenue_before_tax for total revenue, segment mix and company concentration

### 3. Row vs reservation

Give one example question where counting rows would be wrong.

> Your answer: "How many bookings do we have in March?" Counting rows counts nights, not bookings. March has 70 rows but only 32 reservations

### 4. Schema fields

Is there an `otel_challenge_token` column in the official schema? If so, what is it used for?

> Your answer: nope

### 5. Default OTB filters

Which `reservation_status` and `financial_status` values are excluded from default OTB?

> Your answer: exclude reservation_status = 'Cancelled' and financial_status = 'Provisional'

### 6. Stay date vs property date

When can `property_date` differ from `stay_date`, and which field drives monthly OTB?

> Your answer: it can differ from stay_date on rows near the night audit boundary, monthly OTB driven by stay_date

### 7. Point-in-time OTB

How does `as_of_utc` change which cancelled rows are included in `get_as_of_otb`?

> Your answer: cancelled rows are included only if they got cancelled after as_of_utc, since they were still on the books at that time. rows cancelled at or before as_of_utc, or created after it, are excluded

### 8. Block vs transient

How does `is_block` affect a “group vs transient mix” question?

> Your answer: is_block being true marks group/block rooms and false marks transient. The block-vs-transient tool splits on this flag

### 9. List pagination

How many reservations does the data site show per list page?

> Your answer: 100

### 10. Pagination completeness

How will you prove you did not miss the last list page during ETL?

> Your answer: clicked Next while reading "Page N of M" until N = M, and checked Next was then disabled. Scraped ids = header total (254), no duplicates. Row counts and the sha256 match /verify.

### 11. Tool grain

For `get_otb_summary`, what is the difference between `row_count` and `reservation_count`?

> Your answer: row_count is stay-night rows. reservation_count is distinct reservation_id.

### 12. Human-in-the-loop

Why must `get_as_of_otb` be gated behind approval, and what goes wrong if it is not?

> Your answer: it rebuilds a past book, costs more, and its numbers look like today's OTB. Without approval the agent could run it unasked, or a past figure could be read as current. The GM confirms the date first.

### 13. Skill vs tool

Name one revenue-manager question that should load a **skill** but call **`get_segment_mix`**, not raw SQL.

> Your answer: "Are we too dependent on OTA?" loads the segment-mix-ota-dependency skill, the skill then has it call the get_segment_mix tool, which returns the shares.

---

## ETL design (one line)

Describe pagination strategy + idempotency approach + **anchor date** you will
scrape against (must match `/verify` on load day).

> Your answer: a Playwright scrape at 100 per page, clicking Next until N = M, then every detail page. The load truncates and reloads in one transaction and appends a load_manifest row. Anchor date 2026-11-29, reconciled against /verify the same day.
