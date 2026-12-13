-- Every figure the CMA printed more than once, and whether the printings agree. Four kinds of figure are
-- repeated: the industry total (every CIS report lists every quarter back to 2018), the fund-type split (up to
-- eight quarters per report), each scheme's assets (printed again as "previous quarter" in the next bulletin) and
-- the monthly interest rates (each month in three to sixteen bulletins).
with printings as (
    select 'industry total' as dataset, 'total' as item, quarter_end as period, report_period as printed_in,
           file, value
    from {{ ref('int_cis__fund_type_observations') }}
    where fund_type = 'total' and table_shape = 'tall'

    union all

    select 'fund type', fund_type, quarter_end, report_period, file, value
    from {{ ref('int_cis__fund_type_observations') }}
    where fund_type in ('money_market', 'fixed_income', 'equity')

    union all

    select 'scheme', scheme, quarter_end,
           make_date(substring(file from 'bulletin_(\d{4})')::int, substring(file from '_q(\d)')::int * 3, 1),
           file, aum_kes
    from {{ ref('int_bulletin__scheme_values') }}
    where aum_kes is not null and scheme not like 'unmatched%'

    union all

    select 'interest rate', measure, month, bulletin_quarter_end, file, value
    from {{ ref('int_rates__printed') }}
    where value is not null
),

summary as (
    select
        dataset,
        item,
        period,
        count(*) as printings,
        count(distinct value) as distinct_values,
        (array_agg(value order by printed_in, file))[1] as first_printed,
        (array_agg(value order by printed_in desc, file desc))[1] as last_printed,
        min(value) as lowest,
        max(value) as highest,
        (array_agg(file order by printed_in, file))[1] as first_file,
        (array_agg(file order by printed_in desc, file desc))[1] as last_file
    from printings
    group by 1, 2, 3
)

select
    *,
    case when dataset = 'interest rate' then last_printed - first_printed
         else (last_printed - first_printed) / nullif(first_printed, 0) end as revision,
    case when dataset = 'interest rate' then highest - lowest
         else (highest - lowest) / nullif(abs(last_printed), 0) end as spread,
    -- Some quarters are printed once in billions to two decimals and once in shillings, so two printings count as
    -- the same figure when they differ by no more than that rounding (KSh 5m) or by the project's tolerance.
    case when dataset = 'interest rate' then highest - lowest > 0.005
         else highest - lowest > greatest(5e6, {{ var('same_figure_tolerance') }} * abs(last_printed)) end as restated
from summary
where printings > 1
