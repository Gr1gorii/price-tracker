{% test unique_combination(model, columns) %}
-- Combinations of the given columns that appear more than once.
select {{ columns | join(', ') }}, count(*) as n
from {{ model }}
group by {{ columns | join(', ') }}
having count(*) > 1
{% endtest %}
