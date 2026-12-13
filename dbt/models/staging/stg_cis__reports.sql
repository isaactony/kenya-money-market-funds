-- One row per CIS report, taken from the Internet Archive's copy of cmarcp.or.ke.
select
    file,
    to_timestamp(archived_at, 'YYYYMMDDHH24MISS')::date as archived_on,
    original_url,
    wayback_url,
    bytes::bigint as bytes,
    sha256
from {{ source('raw', 'cis_reports') }}
