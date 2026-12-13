-- Total assets under management for each quarter, from the history table every CIS report opens with
-- ("Percentage growth of assets under management"), which lists every quarter back to March 2018. The value used
-- is the one printed most often, ties going to the latest report.
with printed as (
    select
        (to_date(row_label, 'YYYY-MM') + interval '1 month - 1 day')::date as quarter_end,
        period_ended as report_period,
        value
    from {{ ref('stg_cis__cells') }}
    where row_is_quarter and amount_count = 1
),

votes as (
    select quarter_end, value, count(*) as printings, max(report_period) as latest_report
    from printed
    group by 1, 2
)

select distinct on (quarter_end)
    quarter_end,
    value as total_aum,
    printings,
    sum(printings) over (partition by quarter_end) as all_printings
from votes
order by quarter_end, printings desc, latest_report desc
