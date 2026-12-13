-- The unit trust industry each quarter: total assets and how they split between money market, fixed income,
-- equity and everything else.
--
-- "Everything else" is the total less the other three. The reports moved balanced funds out of "other funds" in
-- 2022 and split special funds out in 2024, so the printed "other" and "special" lines do not mean the same thing
-- across the years, while the remainder does.
--
-- Each figure is the one printed most often across the reports that carry it, ties going to the latest report.
with fund_votes as (
    select quarter_end, fund_type, value, count(*) as printings, max(report_period) as latest_report
    from {{ ref('int_cis__fund_type_observations') }}
    where fund_type in ('money_market', 'fixed_income', 'equity')
    group by 1, 2, 3
),

funds as (
    select distinct on (quarter_end, fund_type) quarter_end, fund_type, value
    from fund_votes
    order by quarter_end, fund_type, printings desc, latest_report desc
),

pivoted as (
    select
        t.quarter_end,
        t.total_aum,
        max(case when f.fund_type = 'money_market' then f.value end) as money_market,
        max(case when f.fund_type = 'fixed_income' then f.value end) as fixed_income,
        max(case when f.fund_type = 'equity' then f.value end) as equity
    from {{ ref('int_cis__industry_totals') }} as t
    left join funds as f using (quarter_end)
    group by 1, 2
),

cpi as (
    select * from {{ ref('int_cpi_monthly') }}
)

select
    p.quarter_end,
    p.total_aum / 1e9 as total_aum_bn,
    p.money_market / 1e9 as money_market_bn,
    p.fixed_income / 1e9 as fixed_income_bn,
    p.equity / 1e9 as equity_bn,
    (p.total_aum - p.money_market - p.fixed_income - p.equity) / 1e9 as everything_else_bn,
    p.money_market / p.total_aum as money_market_share,
    p.fixed_income / p.total_aum as fixed_income_share,
    (p.total_aum - p.money_market - p.fixed_income - p.equity) / p.total_aum as everything_else_share,
    p.total_aum * cpi.to_base_shillings / 1e9 as total_aum_real_bn,
    p.total_aum / lag(p.total_aum) over (order by p.quarter_end) - 1 as total_growth_qoq,
    (p.total_aum - lag(p.total_aum) over (order by p.quarter_end)) / 1e9 as total_change_bn,
    (p.money_market - lag(p.money_market) over (order by p.quarter_end)) / 1e9 as money_market_change_bn
from pivoted as p
left join cpi on cpi.month = date_trunc('month', p.quarter_end)::date
