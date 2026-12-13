{# The asset class a line of text describes, or null. Order matters: "off-shore" first (the bulletins split it into listed and unlisted), "not listed" before "listed", and both
   before "Government", because the listed-securities label says "excluding those issued by the Government". #}
{% macro asset_class(text) -%}
    case
        when {{ text }} ~* '^\s*total' then 'total'
        when {{ text }} ~* 'off.?shore' then 'offshore'
        when {{ text }} ~* 'not listed|unlisted|any other security' then 'unlisted_securities'
        when {{ text }} ~* 'listed' then 'listed_securities'
        when {{ text }} ~* 'govern|govt|\mgok\M' then 'government_securities'
        when {{ text }} ~* 'fixed|time deposit' then 'fixed_deposits'
        when {{ text }} ~* 'cash|demand' then 'cash_and_demand_deposits'
        when {{ text }} ~* 'other (collective|cis)' then 'other_schemes'
        when {{ text }} ~* 'immovable|property' then 'property'
        when {{ text }} ~* 'alternative' then 'alternative'
    end
{%- endmacro %}
