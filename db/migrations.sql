-- Migrations applied after db/schema.sql (which is copied unchanged from the brief).

-- 001: drop the rate_plan_code foreign key.
-- The data site's Rate plans tab lists 8 codes, but reservations use 16
-- (e.g. GOORO, DLYBB, OCHEARLY, BARCBB). /verify expects rate_plan_lookup_rows = 8,
-- so we keep the lookup exactly as published instead of inventing rows, and
-- drop the FK. Tools that need plan_family use a LEFT JOIN.
alter table public.reservations_hackathon
  drop constraint if exists reservations_hackathon_rate_plan_code_fkey;
