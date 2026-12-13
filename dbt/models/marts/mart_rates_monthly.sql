-- Kenya's monthly interest rates as the CMA's bulletins print them, with inflation and the real rates that
-- follow. The 91-day Treasury bill is what money market funds largely hold and what their managers benchmark
-- against, and the bank savings rate is what most of their customers would otherwise have earned.
--
-- The bulletins print the Central Bank's figures, so each month is also compared with the IMF's copy of the same
-- series. Where the bulletin value is more than one point away, the bulletin row was misaligned (a column shifted
-- by a month in 2012, a garbled April 2018 row) and the IMF value is used instead. The IMF deposit rate is a
-- different series (it runs two to four points higher), so the deposit rate is always the bulletin's.
-- Real rates use the exact form (1 + r) / (1 + inflation) - 1.
with cma as (
    select month, measure, value from {{ ref('int_rates__monthly') }}
),

imf as (
    select month, measure, value from {{ ref('stg_imf__interest_rates') }}
    where measure in ('tbill_91', 'savings', 'lending', 'cbr')
),

-- A month no bulletin printed (March 2012, June 2013) is taken from the IMF as well.
chosen as (
    select
        coalesce(cma.month, imf.month) as month,
        coalesce(cma.measure, imf.measure) as measure,
        case when cma.value is null or abs(cma.value - imf.value) > 1 then imf.value else cma.value end as value,
        cma.value is null or abs(cma.value - imf.value) > 1 as replaced_from_imf
    from cma
    full join (select * from imf where month >= '2012-01-01') as imf using (month, measure)
),

rates as (
    select
        month,
        max(case when measure = 'tbill_91' then value end) as tbill_91,
        -- a deposit rate no higher than the savings rate is a copied cell (April 2015, see known_source_issues)
        case when max(case when measure = 'deposit' then value end) > max(case when measure = 'savings' then value end)
             then max(case when measure = 'deposit' then value end) end as deposit,
        max(case when measure = 'savings' then value end) as savings,
        max(case when measure = 'lending' then value end) as lending,
        max(case when measure = 'cbr' then value end) as cbr,
        coalesce(bool_or(replaced_from_imf), false) as any_value_from_imf
    from chosen
    group by 1
)

select
    r.*,
    c.inflation_yoy_pct as inflation,
    100 * ((1 + r.tbill_91 / 100) / (1 + c.inflation_yoy_pct / 100) - 1) as real_tbill_91,
    100 * ((1 + r.savings / 100) / (1 + c.inflation_yoy_pct / 100) - 1) as real_savings,
    100 * ((1 + r.deposit / 100) / (1 + c.inflation_yoy_pct / 100) - 1) as real_deposit,
    r.tbill_91 - r.savings as tbill_over_savings
from rates as r
left join {{ ref('int_cpi_monthly') }} as c using (month)
