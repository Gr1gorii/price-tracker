{% macro differs(a, b, tolerance=0) %}
    -- true when exactly one side is null, or both are set and differ by more than the tolerance
    (({{ a }} is null) <> ({{ b }} is null) or abs({{ a }} - {{ b }}) > {{ tolerance }})
{% endmacro %}
