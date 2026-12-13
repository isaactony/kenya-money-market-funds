-- Every printed rate with its resolved month. A month appears in up to five bulletins.
select
    r.file,
    r.bulletin_quarter_end,
    d.month,
    r.measure,
    r.value,
    r.value_status,
    r.value_text,
    r.row_label,
    r.quarter_heading,
    d.printed_date_disagrees,
    r.page,
    r.line
from {{ ref('stg_bulletin__rates') }} as r
join {{ ref('int_rates__dated') }} as d using (file, row_order)
