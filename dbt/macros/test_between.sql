{% test between(model, column_name, min_value, max_value) %}
-- Rows where the column is outside [min_value, max_value]; nulls pass.
select {{ column_name }}
from {{ model }}
where {{ column_name }} < {{ min_value }} or {{ column_name }} > {{ max_value }}
{% endtest %}
