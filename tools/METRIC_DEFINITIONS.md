# Metric definitions

**Stay rows vs reservations vs room nights.** `reservations_hackathon` has one row per
reservation per night stayed. `row_count` counts those rows (nights of bookings).
`reservation_count` is `count(distinct reservation_id)`: one per booking however long.
`room_nights` is `sum(number_of_spaces)`: rooms x nights. Example: 2 rooms for 3 nights =
3 rows, 1 reservation, 6 room nights. Never report rows as "bookings".

**Revenue.** `daily_room_revenue_before_tax` is room only: used for ADR (room revenue /
room nights) and "room revenue". `daily_total_revenue_before_tax` adds packages and
breakfast: used for "revenue", segment shares and concentration.

**Default OTB.** Posted and not cancelled (`vw_stay_night_base`): exclude
`reservation_status = 'Cancelled'` and `financial_status = 'Provisional'` unless the question
asks for them. `get_otb_summary` opts in one at a time: `exclude_cancelled=False` adds
cancelled rows, `include_provisional=True` adds Provisional (tentative, unposted) rows; the
result's `universe` names what is in. Months are stay months on `stay_date` (half-open `[1st, 1st of next month)`),
never `property_date` or `create_datetime`. The book is anchored to the scrape date
(`anchor_date` in `etl/SCRAPE_MANIFEST.json`); "future" means `stay_date >= anchor_date`.

**Pickup window.** `get_pickup_delta` filters on booking time (`create_datetime`, stored in UTC).
The window starts at 00:00 Europe/London on (today - N days), converted to UTC (00:00Z in
winter, 23:00Z the previous day in summer), and ends now. Stay rows are then limited to
`stay_date >= future_stay_from`.

**Point in time.** `get_as_of_otb` counts a Posted row if it was created by `as_of_utc` and
was not cancelled at that instant (`cancellation_datetime > as_of_utc` still counts).

**Effective macro group.** `market_code_lookup.macro_group` is static. The effective group
comes from `market_macro_group_history` for the row's `stay_date` (`valid_from <= stay_date <
valid_to`, open-ended when `valid_to` is null), e.g. PROM is Retail before 2025-06-01 and
Leisure Group after. `vw_segment_stay_night.effective_macro_group` applies this.

**Block vs transient.** Split on `is_block`. Concentration uses named companies' share of the
month's total revenue (`top_named_companies`); the brief's `top_companies` maps a missing
company to 'Transient'.
