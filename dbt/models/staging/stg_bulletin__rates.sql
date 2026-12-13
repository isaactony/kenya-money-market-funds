-- The bulletins' monthly rates table, one row per month and rate as printed. A bulletin's own quarter comes from
-- its file name (bulletin_2026_q3.pdf). Dashes, "N/A" and blank cells become nulls but keep their status, so a
-- month the bulletin had no figure for is not confused with a figure that failed to parse.
with source as (
    select * from {{ source('raw', 'bulletin_rates') }}
)
select
    file,
    make_date(substring(file from 'bulletin_(\d{4})')::int,
              substring(file from '_q(\d)')::int * 3, 1) as bulletin_quarter_end,
    page::int as page,
    line::int as line,
    row_order::int as row_order,
    quarter_heading,
    row_label,
    label_month::int as label_month,
    nullif(substring(label_year from '^\d{4}'), '')::int as label_year,
    nullif(heading_year, '')::int as heading_year,
    measure,
    value_text,
    case
        when value_text ~ '^-?\d+(\.\d+)?$' then value_text::numeric
    end as value,
    case
        when value_text is null then 'blank'
        when value_text ~ '^-?\d+(\.\d+)?$' then 'value'
        when value_text ~ '^[-–]+$' then 'dash'
        else 'unreadable'
    end as value_status
from source
where file >= 'bulletin_2010'
