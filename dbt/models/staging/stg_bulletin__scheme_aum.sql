-- The bulletins' scheme table, one row per amount. A scheme name that wrapped onto two lines in the PDF
-- ("British American Unit Trust" / "Scheme") is joined back together here.
with source as (
    select * from {{ source('raw', 'bulletin_scheme_aum') }}
)
select
    file,
    page::int as page,
    line::int as line,
    column_index::int as column_index,
    row_label,
    label_above,
    case
        when row_label ~ '^(Scheme|Trust Scheme|Unit Trust Scheme)$' and label_above is not null
            then label_above || ' ' || row_label
        else row_label
    end as scheme_label,
    value_text,
    case when value_text ~ '\d' then replace(value_text, ',', '')::numeric end as value_as_printed
from source
where file >= 'bulletin_2017'
