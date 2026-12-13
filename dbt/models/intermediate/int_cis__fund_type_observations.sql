-- Every printing of a fund type's assets in a CIS report, with the quarter it refers to.
--
-- Two kinds of table carry these figures. Wide tables have quarters across the top and fund types down the side
-- ("Assets under management in various funds", "Performance of Funds"). Tall tables have quarters down the side
-- and fund types across the top (the money market against fixed income history). The same quarter is printed in
-- up to eight reports, so this model keeps every printing and later models compare them.
with wide_cells as (
    select
        *,
        case
            when row_label ~* '^funds?$' then label_above || ' ' || row_label
            when coalesce(row_label, '') = '' then label_above
            else row_label
        end as label
    from {{ ref('stg_cis__cells') }}
    where not row_is_quarter
      and header_quarter is not null
      and amount_count >= 2
),

typed as (
    select
        *,
        case
            when label ~* '^money\s*market( funds?)?$' then 'money_market'
            when label ~* '^fixed income( funds?)?$' then 'fixed_income'
            when label ~* '^equity( funds?)?$' then 'equity'
            when label ~* '^balanced( funds?)?$' then 'balanced'
            when label ~* '^special( funds?)?$' then 'special'
            when label ~* '^other( funds?)?\*?$' then 'other'
            when label ~* '^total( aum)?$' then 'total'
        end as fund_type
    from wide_cells
),

-- Rows of one table sit on nearby lines and share a column count. A "Total" row only counts when it closes a
-- table that also has a money market row, so the total of, say, the special funds table is not mistaken for
-- the industry total.
blocked as (
    select
        *,
        sum(case when line - coalesce(prev_line, -99) > 4 then 1 else 0 end)
            over (partition by file, amount_count order by line, column_index) as block
    from (
        select *, lag(line) over (partition by file, amount_count order by line, column_index) as prev_line
        from typed
        where fund_type is not null
    ) t
),

-- A block of rows counts as a fund-type table only if it adds up to the industry: its total row, or the sum of
-- its fund types, within 2% of the industry total for that quarter in at least one column. That keeps out the
-- per-fund instrument tables, whose rows are also labelled "Money Market Fund".
industry as (
    select * from {{ ref('int_cis__industry_totals') }}
),

block_columns as (
    select
        file, amount_count, block, header_quarter,
        max(case when fund_type = 'total' then value end) as total_row,
        sum(case when fund_type <> 'total' then value end) as sum_of_types,
        count(distinct fund_type) filter (where fund_type <> 'total') as types
    from blocked
    group by 1, 2, 3, 4
),

good_blocks as (
    select distinct b.file, b.amount_count, b.block
    from block_columns as b
    join industry as i
      on i.quarter_end = (to_date(b.header_quarter, 'YYYY-MM') + interval '1 month - 1 day')::date
    where b.types >= 3
      and (abs(b.total_row - i.total_aum) / i.total_aum < 0.02
           or abs(b.sum_of_types - i.total_aum) / i.total_aum < 0.02)
),

wide as (
    select b.*
    from blocked as b
    join good_blocks using (file, amount_count, block)
),

tall as (
    select
        *,
        case
            when tall_columns is null and amount_count = 1 then 'total'
            when array_length(string_to_array(tall_columns, ' | '), 1) = amount_count
                then split_part(tall_columns, ' | ', column_index + 1)
        end as fund_type
    from {{ ref('stg_cis__cells') }}
    where row_is_quarter
)

select
    file,
    period_ended as report_period,
    page,
    line,
    'wide' as table_shape,
    amount_count || '-' || block as table_block,
    fund_type,
    (to_date(header_quarter, 'YYYY-MM') + interval '1 month - 1 day')::date as quarter_end,
    value,
    value_text
from wide

union all

select
    file,
    period_ended,
    page,
    line,
    'tall',
    null,
    fund_type,
    (to_date(row_label, 'YYYY-MM') + interval '1 month - 1 day')::date,
    value,
    value_text
from tall
where fund_type is not null
