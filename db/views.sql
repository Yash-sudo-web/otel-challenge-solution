-- Semantic views: the ONLY things agent-facing tools read. Tools never touch
-- reservations_hackathon directly, so the default filters live in one place.

-- 1. Default OTB universe: not cancelled AND Posted. One row per reservation x stay_date.
create or replace view public.vw_stay_night_base as
select r.*
from public.reservations_hackathon r
where r.reservation_status <> 'Cancelled'
  and r.financial_status = 'Posted';

-- 2. Base universe + the market's macro group AS OF THE STAY DATE.
--    market_macro_group_history wins when a row covers the stay date (e.g. PROM was
--    Retail until 2025-06-01, Leisure Group after); otherwise fall back to the static
--    macro_group on market_code_lookup.
create or replace view public.vw_segment_stay_night as
select
  b.*,
  coalesce(h.macro_group, m.macro_group) as effective_macro_group,
  m.market_name
from public.vw_stay_night_base b
join public.market_code_lookup m on m.market_code = b.market_code
left join lateral (
  select h.macro_group
  from public.market_macro_group_history h
  where h.market_code = b.market_code
    and b.stay_date >= h.valid_from
    and (h.valid_to is null or b.stay_date < h.valid_to)
  order by h.valid_from desc
  limit 1
) h on true;

-- 3. Every stay row with explicit flags. Used only when a caller opts out of the
--    defaults: get_otb_summary(exclude_cancelled=False) and get_as_of_otb, which must
--    see rows that were live at a past instant but are cancelled today.
create or replace view public.vw_stay_night_all as
select
  r.*,
  (r.reservation_status = 'Cancelled')   as is_cancelled,
  (r.financial_status = 'Provisional')   as is_provisional
from public.reservations_hackathon r;
