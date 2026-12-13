-- Every money market fund and its assets, from the fund-by-fund tables the CIS reports carry from March 2025.
-- Rows are printed as "scheme | fund | amount". The closing total row is kept apart so the funds can be checked
-- against it.
with rows as (
    select
        file,
        period_ended as quarter_end,
        line,
        row_label,
        value,
        row_label ~* '^total' as is_total_row
    from {{ ref('stg_cis__cells') }}
    where fund_section = 'money_market' and amount_count = 1 and not row_is_quarter
),


-- Wide gaps inside a name can split it further ("Sanlam | Unit Trust Scheme | SanlamAllianz | Money Market Fund"),
-- so the scheme is every piece up to the first one that ends like a scheme name, and the fund is the rest.
parts as (
    select rows.*, string_to_array(row_label, ' | ') as pieces
    from rows
),

split as (
    select
        parts.*,
        coalesce((
            select min(i) from generate_subscripts(pieces, 1) as i
            where pieces[i] ~* '(scheme|funds|trust|ltd|limited|managers|capital|bank)\s*$'
              and i < array_length(pieces, 1)
        ), case when array_length(pieces, 1) > 1 then 1 end) as scheme_pieces
    from parts
)

select
    file,
    quarter_end,
    line,
    is_total_row,
    case when not is_total_row and scheme_pieces is not null
         then nullif(array_to_string(pieces[1:scheme_pieces], ' '), '') end as scheme_as_printed,
    case when is_total_row or scheme_pieces is null then row_label
         else array_to_string(pieces[scheme_pieces + 1:], ' ') end as fund_as_printed,
    value as aum_kes,
    case when row_label ~* '(USD|dollar)' then 'USD' else 'KES' end as currency
from split
