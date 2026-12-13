-- The CMA's own average money market fund yield, which its CIS reports printed for 2019 and early 2020 and
-- then stopped, set against the 91-day Treasury bill rate and inflation for the same month. The March 2020
-- report repeats the December 2019 figures word for word, so it is kept but marked.
with y as (
    select
        *,
        coalesce(observed_on, period_ended) as as_of,
        lag(effective_annual_rate_pct) over (partition by currency order by period_ended) = effective_annual_rate_pct
            and lag(daily_yield_pct) over (partition by currency order by period_ended) = daily_yield_pct
            as repeats_previous_report
    from {{ ref('stg_cis__yields') }}
)

select
    y.period_ended as report_period,
    y.as_of,
    y.observed_on is not null as date_printed,
    y.currency,
    y.daily_yield_pct,
    y.effective_annual_rate_pct,
    coalesce(y.repeats_previous_report, false) as repeats_previous_report,
    r.tbill_91,
    r.savings,
    r.inflation,
    y.effective_annual_rate_pct - r.tbill_91 as yield_over_tbill,
    100 * ((1 + y.effective_annual_rate_pct / 100) / (1 + r.inflation / 100) - 1) as real_yield
from y
left join {{ ref('mart_rates_monthly') }} as r on r.month = date_trunc('month', y.as_of)::date
