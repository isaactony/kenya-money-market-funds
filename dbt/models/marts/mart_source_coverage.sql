-- Which of the CMA's datasets cover each quarter, and from which document, so the gaps are visible: the bulletins'
-- scheme and asset-class tables, the CIS reports' fund-type and fund-by-fund tables, the official average yield,
-- and the monthly rates.
with quarters as (
    select (generate_series('2016-10-01'::date, '2026-04-01'::date, interval '3 months') + interval '3 months - 1 day')::date as quarter_end
),

found as (
    select distinct quarter_end, 'Scheme assets (bulletin)' as dataset from {{ ref('mart_scheme_quarterly') }}
    union all
    select distinct quarter_end, case when source_document like 'cis%' then 'Asset classes (CIS report)' else 'Asset classes (bulletin)' end from {{ ref('mart_asset_mix') }}
    union all
    select distinct quarter_end, 'Industry total (CIS report)' from {{ ref('int_cis__industry_totals') }}
    union all
    select distinct quarter_end, 'Fund types (CIS report)' from {{ ref('int_cis__fund_type_observations') }}
    where fund_type = 'money_market'
    union all
    select distinct quarter_end, 'Fund by fund (CIS report)' from {{ ref('mart_mmf_funds') }}
    union all
    select distinct report_period, 'Average yield (CIS report)' from {{ ref('mart_mmf_yields') }}
    where not repeats_previous_report
    union all
    select distinct (date_trunc('quarter', month) + interval '3 months - 1 day')::date, 'Interest rates (bulletin)'
    from {{ ref('mart_rates_monthly') }} where tbill_91 is not null
),

datasets as (
    select distinct dataset from found
)

select
    q.quarter_end,
    d.dataset,
    exists (select 1 from found f where f.quarter_end = q.quarter_end and f.dataset = d.dataset) as covered
from quarters as q
cross join datasets as d
