-- The month each row of a bulletin's rates table refers to.
--
-- The month name is always right, but the year can come from two places that sometimes disagree: the row label
-- ("Apr-2016") and the quarter heading above it ("Q2.2017"). One bulletin prints April to June 2016 under a
-- Q2.2017 heading, another prints May and June 2019 under Q2.2018, and others leave a heading out so the previous
-- year carries over. Where the two agree, or only one is printed, that is the date. Where they disagree, the date
-- is whichever of the two fits the nearest rows that do agree, since a table lists consecutive months. The
-- disagreeing rows are marked and mart_checks reports them.
with rows as (
    select distinct
        file, bulletin_quarter_end, row_order, row_label, quarter_heading, label_month, label_year, heading_year
    from {{ ref('stg_bulletin__rates') }}
),

indexed as (
    select
        *,
        label_year * 12 + label_month - 1 as label_index,
        heading_year * 12 + label_month - 1 as heading_index,
        case
            when label_year is null then heading_year * 12 + label_month - 1
            when heading_year is null or label_year = heading_year then label_year * 12 + label_month - 1
        end as agreed_index
    from rows
),

resolved as (
    select
        i.*,
        coalesce(
            i.agreed_index,
            (
                select case
                    when abs(i.label_index - (n.agreed_index + i.row_order - n.row_order))
                         <= abs(i.heading_index - (n.agreed_index + i.row_order - n.row_order))
                        then i.label_index
                    else i.heading_index
                end
                from indexed as n
                where n.file = i.file and n.agreed_index is not null
                order by abs(n.row_order - i.row_order), n.row_order
                limit 1
            )
        ) as month_index
    from indexed as i
)

select
    file,
    bulletin_quarter_end,
    row_order,
    row_label,
    quarter_heading,
    make_date((month_index / 12)::int, (month_index % 12)::int + 1, 1) as month,
    agreed_index is null as printed_date_disagrees,
    case when agreed_index is null then
        case when month_index = label_index then 'heading' else 'label' end
    end as wrong_part
from resolved
