-- What the schemes held, from the asset-class table the CIS reports carry from 2025. Off-shore listed and
-- unlisted investments are added together, as the bulletins print them.
with cells as (
    select
        c.file,
        c.period_ended as quarter_end,
        c.line,
        c.row_label,
        c.value,
        {{ asset_class('c.row_label') }} as asset_class
    from {{ ref('stg_cis__cells') }} as c
    where c.period_ended >= '2025-01-01' and c.fund_section is null and c.column_index = 0 and c.amount_count <= 2
      and c.value > 1e8
),

-- The table is the run of asset-class rows in the twenty lines above a total row equal to the industry total,
-- taking the first such total whose rows add up to it (to within 0.5%).
candidates as (
    select c.file, c.line as last_line, c.value as total
    from cells as c
    join {{ ref('int_cis__industry_totals') }} as t on t.quarter_end = c.quarter_end
    where c.asset_class = 'total' and abs(c.value - t.total_aum) < 0.005 * t.total_aum
),

windows as (
    select k.file, k.last_line
    from candidates as k
    join cells as c on c.file = k.file and c.line between k.last_line - 20 and k.last_line - 1
    where c.asset_class <> 'total'
    group by k.file, k.last_line, k.total
    having abs(sum(c.value) - k.total) < 0.005 * k.total
),

chosen as (
    select file, min(last_line) as last_line from windows group by 1
)

select
    c.file,
    c.quarter_end,
    c.asset_class,
    count(*) as printed_rows,
    string_agg(c.row_label, ' + ' order by c.line) as labels_as_printed,
    sum(c.value) as value_kes
from cells as c
join chosen as e using (file)
where c.line between e.last_line - 20 and e.last_line and c.asset_class is not null
group by 1, 2, 3
