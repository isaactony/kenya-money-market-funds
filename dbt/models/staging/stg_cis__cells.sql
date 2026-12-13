-- Every shilling amount in the CIS reports, typed. `period_ended` is the quarter the report covers.
select
    file,
    period_ended::date as period_ended,
    page::int as page,
    line::int as line,
    caption_above,
    caption_below,
    nullif(fund_section, '') as fund_section,
    row_label,
    nullif(label_above, '') as label_above,
    row_is_quarter::boolean as row_is_quarter,
    column_index::int as column_index,
    amount_count::int as amount_count,
    value_text,
    replace(value_text, ',', '')::numeric as value,
    nullif(header_quarter, '') as header_quarter,
    nullif(tall_columns, '') as tall_columns,
    header_text
from {{ source('raw', 'cis_cells') }}
