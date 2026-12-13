-- Each unit trust scheme's assets at the end of each quarter, from the CMA's quarterly statistical bulletins.
-- Most quarters are printed twice, once as the latest quarter and again as the previous quarter in the next
-- bulletin. The later printing is used, since that is the CMA's revised figure; mart_restatements lists the
-- quarters where the two differ.
with printed as (
    select v.*, row_number() over (partition by quarter_end, scheme order by file desc) as recency
    from {{ ref('int_bulletin__scheme_values') }} as v
    where aum_kes is not null
),

latest as (
    select quarter_end, scheme, aum_kes, file
    from printed
    where recency = 1 and scheme <> '__total__'
),

totals as (
    select quarter_end, sum(aum_kes) as schemes_total from latest group by 1
),

ranked as (
    select
        l.*,
        l.aum_kes / t.schemes_total as share,
        rank() over (partition by l.quarter_end order by l.aum_kes desc) as rank_in_quarter
    from latest as l
    join totals as t using (quarter_end)
)

select
    quarter_end,
    scheme,
    aum_kes / 1e9 as aum_bn,
    share,
    rank_in_quarter,
    (aum_kes - lag(aum_kes) over (partition by scheme order by quarter_end)) / 1e9 as change_bn,
    file as source_bulletin
from ranked
