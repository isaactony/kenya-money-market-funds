-- One value per month and rate. Most months are printed in three to sixteen bulletins. The value used is the one
-- printed most often, with ties going to the latest bulletin. That outvotes one-off typos (a deposit rate printed
-- as -18) and a column printed a month out of line, and it keeps a revision once later bulletins carry it.
with printed as (
    select * from {{ ref('int_rates__printed') }} where value is not null
),

votes as (
    select
        month,
        measure,
        value,
        count(*) as printings,
        max(bulletin_quarter_end) as latest_printing
    from printed
    group by 1, 2, 3
),

ranked as (
    select
        *,
        row_number() over (partition by month, measure order by printings desc, latest_printing desc) as rank,
        sum(printings) over (partition by month, measure) as all_printings,
        count(*) over (partition by month, measure) as distinct_values
    from votes
)

select
    month,
    measure,
    value,
    printings as printings_of_value,
    all_printings,
    distinct_values
from ranked
where rank = 1
