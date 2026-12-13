-- Each scheme's assets as printed in each bulletin, in shillings, with the month the column refers to.
-- The column order and units differ between bulletins, so they come from the bulletin_cis_layouts seed rather
-- than from the header text, which is wrong in a few bulletins (Dec-24 for December 2023, 31-Jun-21).
-- Ziidi's three funds are printed as separate schemes and are added together here.
with cells as (
    select
        c.*,
        l.multiplier,
        case c.column_index
            when 0 then l.column_0_month
            when 1 then nullif(l.column_1_month, '')
        end as month_text
    from {{ ref('stg_bulletin__scheme_aum') }} as c
    join {{ ref('bulletin_cis_layouts') }} as l using (file)
),

named as (
    select
        cells.*,
        p.scheme,
        count(*) over (partition by cells.file, cells.line, cells.column_index) as pattern_matches
    from cells
    left join {{ ref('scheme_patterns') }} as p on cells.scheme_label ~ p.pattern
    where month_text is not null
)

select
    file,
    (to_date(month_text, 'YYYY-MM') + interval '1 month - 1 day')::date as quarter_end,
    coalesce(scheme, 'unmatched: ' || scheme_label) as scheme,
    count(*) as printed_rows,
    string_agg(scheme_label, ' + ' order by line) as labels_as_printed,
    min(page) as page,
    min(line) as line,
    sum(value_as_printed * multiplier) as aum_kes,
    bool_or(value_as_printed is null) as printed_as_dash,
    max(pattern_matches) as pattern_matches
from named
group by 1, 2, 3
