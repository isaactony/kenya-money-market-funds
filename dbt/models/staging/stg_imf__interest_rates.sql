-- Kenya's monthly interest rates as the IMF publishes them. Only the shilling series are kept.
select
    case indicator
        when 'GSTBILY_RT_PT_A_PT' then 'tbill_91'
        when 'MFS135_RT_PT_A_PT' then 'deposit'
        when 'MFS174_RT_PT_A_PT' then 'savings'
        when 'MFS162_RT_PT_A_PT' then 'lending'
        when 'MFS166_RT_PT_A_PT' then 'cbr'
    end as measure,
    indicator,
    to_date(replace(period, '-M', '-') || '-01', 'YYYY-MM-DD') as month,
    value::numeric as value
from {{ source('raw', 'imf_interest_rates') }}
where indicator in ('GSTBILY_RT_PT_A_PT', 'MFS135_RT_PT_A_PT', 'MFS174_RT_PT_A_PT', 'MFS162_RT_PT_A_PT',
                    'MFS166_RT_PT_A_PT')
