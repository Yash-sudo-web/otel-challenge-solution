# Where the skill thresholds come from

Checked 2026-11-28. Some thresholds are anchored to published industry figures. Others are house
rules, because no public benchmark sets a number for them. Each skill says which kind it uses.

| Skill rule | Threshold | Kind | Basis |
|---|---|---|---|
| OTA dependency (segment-mix-ota-dependency) | over 35% of revenue = too dependent; 25-35% = watch | Anchored | European hotels took about 30% of overnights through OTAs in 2023 (29.1% OTA only; 31.6% OTA + GDS, weighted) and 50.9% direct. Booking Holdings had 71% of the OTA market. [HOTREC European Hotel Distribution Study 2024](https://ihf.ie/sites/default/files/upload/hotrec_distribution_study_2024.pdf) |
| OTA commission cost | 15-25% of OTA revenue | Anchored | OTA commissions run 15-30%+ ([Cloudbeds, 2026](https://www.cloudbeds.com/articles/online-travel-agencies/commissions/)); Booking.com runs 10-25% ([SiteMinder, 2025](https://www.siteminder.com/r/booking-com-fees/)) |
| Cancellation rate (cancellation-risk) | under 10% low; 10-25% normal; over 25% high; over 40% severe | Anchored | 2025: OTA bookings 21.8% cancelled, direct 10.6% ([Cloudbeds](https://www.cloudbeds.com/articles/online-travel-agencies/commissions/)). Europe 2018: 39.6% on average, Booking.com 50%, Expedia 26.1%, direct 18.2%; lead times over 60 days 65% more likely to cancel ([D-Edge via Hotel Management](https://www.hotelmanagement.net/tech/study-cancelation-rate-at-40-as-otas-push-free-change-policy)) |
| Block share (group-block-concentration) | over 40% of revenue = group-dependent | Anchored | Host Hotels, a large upper-upscale and convention portfolio: transient 61%, group 34%, contract 5% of 2025 room sales ([Form 10-K FY2025](https://www.sec.gov/Archives/edgar/data/1070750/000107075026000054/hst-20251231.htm)) |
| Account concentration | top-3 named accounts over 30% of revenue | Anchored (stricter) | Top-5 customers under 25% of revenue = low, over 50% = high ([CFI, Customer Concentration](https://corporatefinanceinstitute.com/resources/valuation/customer-concentration/)) |
| Pace vs STLY (otb-briefing) | +/-10% | House rule | Pace is compared with the same time last year, but the guidance gives no numeric band ([Lighthouse on Hospitality Net, 2025](https://www.hospitalitynet.org/news/4125663.html)) |
| Pickup (pickup-pace), point-in-time pickup | 20% / 5% in 7 days; 10% / 30% since snapshot | House rule | Same source: no published cut-offs |
| Single segment, MICE + Leisure Group, room-type ADR, rate-vs-volume | 40%, 50%, 90%, 5% | House rule | Judgment, stated as such |

Caveats:
- Industry cancellation rates count bookings. Ours counts room nights in the posted book for one
  stay month, so the bands are a guide, not a like-for-like comparison.
- HOTREC measures share of overnights across about 3,000 European hotels. A single hotel's
  revenue share can differ.
- Host Hotels is a US-listed portfolio of large group-oriented hotels. A smaller city hotel
  would usually carry less group business, so 40% is a high bar.
