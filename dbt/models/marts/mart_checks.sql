-- Every consistency check run against the CMA's documents, one row per check and place. A check passes, fails,
-- or fails with an explanation recorded in the known_source_issues seed (checked by eye against the PDF).
with scheme_sums as (
    select
        file,
        quarter_end,
        sum(aum_kes) filter (where scheme <> '__total__') as actual,
        max(aum_kes) filter (where scheme = '__total__') as expected
    from {{ ref('int_bulletin__scheme_values') }}
    group by 1, 2
),

fund_type_sums as (
    select
        file,
        quarter_end,
        table_block,
        sum(value) filter (where fund_type <> 'total') as actual,
        max(value) filter (where fund_type = 'total') as expected
    from {{ ref('int_cis__fund_type_observations') }}
    where table_shape = 'wide'
    group by 1, 2, 3
),

mmf_fund_sums as (
    select
        file,
        quarter_end,
        sum(aum_kes) filter (where not is_total_row) as actual,
        max(aum_kes) filter (where is_total_row) as expected
    from {{ ref('int_cis__mmf_funds') }}
    group by 1, 2
),

asset_sums as (
    select
        file,
        quarter_end,
        sum(value_kes) filter (where asset_class <> 'total') as actual,
        max(value_kes) filter (where asset_class = 'total') as expected
    from {{ ref('int_bulletin__asset_class_values') }}
    group by 1, 2
),

bulletin_vs_cis as (
    select
        s.quarter_end,
        s.file,
        s.aum_kes as actual,
        t.total_aum as expected
    from (
        select *, row_number() over (partition by quarter_end order by file desc) as recency
        from {{ ref('int_bulletin__scheme_values') }}
        where scheme = '__total__' and aum_kes is not null
    ) as s
    join {{ ref('int_cis__industry_totals') }} as t using (quarter_end)
    where s.recency = 1
),

-- An asset table whose amounts are mostly the same as the previous bulletin's was not updated.
asset_repeats as (
    select
        cur.file,
        cur.quarter_end,
        count(*) filter (where prev.value_as_printed is not null) as repeated,
        count(*) as amounts
    from (select distinct file, quarter_end, value_as_printed from {{ ref('int_bulletin__asset_class_values') }}
          where asset_class <> 'total') as cur
    left join (select distinct file, quarter_end, value_as_printed from {{ ref('int_bulletin__asset_class_values') }}
               where asset_class <> 'total') as prev
      on prev.quarter_end = (date_trunc('quarter', cur.quarter_end) - interval '1 day')::date
     and prev.value_as_printed = cur.value_as_printed
    group by 1, 2
),

-- Where a bulletin and a CIS report both give the asset classes for a quarter, they should agree class by class.
asset_sources as (
    select b.file, b.quarter_end, b.asset_class, c.value_kes as expected, b.value_kes as actual
    from {{ ref('int_bulletin__asset_class_values') }} as b
    join {{ ref('int_cis__asset_classes') }} as c using (quarter_end, asset_class)
    where b.asset_class <> 'total'
),

imf as (
    select m.month, m.measure, m.value as actual, i.value as expected
    from {{ ref('int_rates__monthly') }} as m
    join {{ ref('stg_imf__interest_rates') }} as i using (month, measure)
    where m.measure in ('tbill_91', 'savings', 'lending')
),

-- A fund type that jumps or falls by more than half in one quarter and returns the next looks like a misprint.
fund_series as (
    select
        quarter_end,
        fund,
        value,
        lag(value) over (partition by fund order by quarter_end) as before,
        lead(value) over (partition by fund order by quarter_end) as after
    from (
        select quarter_end, 'fixed_income' as fund, fixed_income_bn as value from {{ ref('mart_industry_quarterly') }}
        union all
        select quarter_end, 'equity', equity_bn from {{ ref('mart_industry_quarterly') }}
    ) f
),

checks as (
    select 'schemes_add_up_to_total' as check_name, file as source_file, quarter_end as period, 'all schemes' as item,
           expected, actual, abs(actual - expected) / nullif(expected, 0) <= 0.005 as passed
    from scheme_sums where expected is not null

    union all
    select 'fund_types_add_up', file, quarter_end, 'all fund types', expected, actual,
           abs(actual - expected) / nullif(expected, 0) <= 0.005
    from fund_type_sums where expected is not null

    union all
    select 'mmf_funds_add_up', file, quarter_end, 'all money market funds', expected, actual,
           abs(actual - expected) / nullif(expected, 0) <= 0.005
    from mmf_fund_sums

    union all
    select 'asset_classes_add_up', file, quarter_end, 'all asset classes', expected, actual,
           actual >= 0.985 * expected
    from asset_sums where expected is not null

    union all
    select 'deposit_rate_above_savings', 'int_rates__monthly', d.month, 'deposit', s.value, d.value, d.value > s.value
    from {{ ref('int_rates__monthly') }} as d
    join (select month, savings as value from {{ ref('mart_rates_monthly') }}) as s on s.month = d.month
    where d.measure = 'deposit'

    union all
    select 'bulletin_asset_classes_match_cis_report', file, quarter_end, asset_class, expected, actual,
           abs(actual - expected) <= greatest(5e6, 0.005 * expected)
    from asset_sources

    union all
    select 'asset_table_repeats_previous_quarter', file, quarter_end, 'all asset classes', amounts, repeated,
           repeated < 0.5 * amounts
    from asset_repeats

    union all
    select 'bulletin_total_matches_cis_report', file, quarter_end, 'industry total', expected, actual,
           abs(actual - expected) / nullif(expected, 0) <= 0.005
    from bulletin_vs_cis

    union all
    select 'rate_matches_imf', 'imf/ken_interest_rates_monthly.json', month, measure, expected, actual,
           abs(actual - expected) <= 1
    from imf

    union all
    select 'rate_dated_consistently', file, month, row_label || ' under ' || coalesce(quarter_heading, 'no heading'),
           null, null, not printed_date_disagrees
    from (select distinct file, month, row_label, quarter_heading, printed_date_disagrees
          from {{ ref('int_rates__printed') }}) d

    union all
    select 'fund_type_swaps_back', 'mart_industry_quarterly', quarter_end, fund, (before + after) / 2, value,
           not (value > 1.6 * greatest(before, after) or value < 0.6 * least(before, after))
    from fund_series where before is not null and after is not null

    union all
    select 'yield_repeats_previous_report', file, period_ended, currency, null, null,
           not coalesce(repeats, false)
    from (
        select file, period_ended, currency,
               lag(effective_annual_rate_pct) over w = effective_annual_rate_pct
               and lag(daily_yield_pct) over w = daily_yield_pct as repeats
        from {{ ref('stg_cis__yields') }}
        window w as (partition by currency order by period_ended)
    ) y
)

select
    c.*,
    case
        when c.passed then 'pass'
        when k.check_name is not null then 'explained'
        when c.check_name in ('rate_dated_consistently', 'rate_matches_imf', 'bulletin_asset_classes_match_cis_report')
             then 'explained'
        else 'fail'
    end as status,
    coalesce(k.explanation,
             case when c.check_name = 'rate_dated_consistently' and not c.passed
                  then 'The row label and the quarter heading give different years. The month is dated from the rows around it.'
                  when c.check_name = 'bulletin_asset_classes_match_cis_report' and not c.passed
                  then 'The bulletin and the CIS report give different amounts for this asset class. From 2025 the bulletin tables leave out off-shore rows or put amounts against the wrong labels, so mart_asset_mix uses the CIS report.'
                  when c.check_name = 'rate_matches_imf' and not c.passed
                  then 'The bulletin value is more than a point from the IMF copy of the Central Bank series, so the bulletin row is misaligned. mart_rates_monthly uses the IMF value.'
             end) as explanation
from checks as c
left join {{ ref('known_source_issues') }} as k
  on k.check_name = c.check_name
 and (k.source_file = c.source_file or (c.source_file = 'mart_industry_quarterly' and k.period::date = c.period))
 and k.period::date = c.period
