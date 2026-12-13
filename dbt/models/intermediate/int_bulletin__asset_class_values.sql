-- The asset-class table, one row per bulletin and asset class, for the quarter the bulletin reports on.
--
-- Labels wrap over two or three lines, so a row is classified on its own label first and on the lines around it
-- only when the label alone is not enough (see the asset_class macro).
--
-- The headers do not say reliably which column is the latest quarter (one bulletin prints March 2023 where it
-- means March 2024), so the column is chosen by its total: the one equal to the bulletin's scheme-table total for
-- the quarter it reports on. A bulletin with no such column is left out and flagged in mart_checks.
with cells as (
    select
        *,
        coalesce(
            {{ asset_class("nullif(row_label, '')") }},
            {{ asset_class("coalesce(label_above, '') || ' ' || coalesce(row_label, '') || ' ' || coalesce(label_below, '')") }}
        ) as asset_class
    from {{ ref('stg_bulletin__asset_classes') }}
),

latest_quarter as (
    select
        file,
        (to_date(greatest(column_0_month, coalesce(nullif(column_1_month, ''), column_0_month)), 'YYYY-MM')
            + interval '1 month - 1 day')::date as quarter_end
    from {{ ref('bulletin_cis_layouts') }}
),

scheme_total as (
    select v.file, v.quarter_end, v.aum_kes
    from {{ ref('int_bulletin__scheme_values') }} as v
    join latest_quarter using (file, quarter_end)
    where v.scheme = '__total__'
),

-- Values in the asset table may be printed in billions while the scheme table is in shillings, or the other way
-- round, so totals are compared after scaling each to shillings by its size.
column_totals as (
    select
        file,
        column_index,
        max(value_as_printed) as printed_total,
        max(case when value_as_printed < 100000 then value_as_printed * 1e9 else value_as_printed end) as total_kes
    from cells
    where asset_class = 'total'
    group by 1, 2
),

chosen as (
    select distinct on (c.file)
        c.file,
        c.column_index,
        s.quarter_end,
        c.total_kes,
        s.aum_kes as scheme_total_kes,
        abs(c.total_kes - s.aum_kes) / nullif(s.aum_kes, 0) as total_gap
    from column_totals as c
    join scheme_total as s using (file)
    order by c.file, abs(c.total_kes - s.aum_kes)
)

select
    cells.file,
    chosen.quarter_end,
    cells.asset_class,
    count(*) as printed_rows,
    string_agg(cells.row_label, ' + ' order by cells.line) as labels_as_printed,
    sum(case when cells.value_as_printed < 100000 then cells.value_as_printed * 1e9
             else cells.value_as_printed end) as value_kes,
    max(chosen.total_gap) as total_gap,
    max(cells.value_as_printed) as value_as_printed
from cells
join chosen on chosen.file = cells.file and chosen.column_index = cells.column_index
where chosen.total_gap < 0.01
group by 1, 2, 3
