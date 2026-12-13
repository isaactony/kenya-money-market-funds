-- One row per CMA document downloaded from cma.or.ke.
select
    kind,
    nullif(year, '')::int as year,
    nullif(quarter, '')::int as quarter,
    file,
    url,
    bytes::bigint as bytes,
    sha256
from {{ source('raw', 'cma_documents') }}
