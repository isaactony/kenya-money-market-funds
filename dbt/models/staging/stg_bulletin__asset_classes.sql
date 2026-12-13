-- The bulletins' asset-class table, one row per amount, with the wrapped label lines kept alongside.
select
    file,
    page::int as page,
    line::int as line,
    column_index::int as column_index,
    row_label,
    label_above,
    label_below,
    value_text,
    case when value_text ~ '\d' then replace(value_text, ',', '')::numeric end as value_as_printed
from {{ source('raw', 'bulletin_asset_classes') }}
