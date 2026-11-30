# Ghostty colours: theme "{{ theme }}" ({{ meta.name }}), written by `bromigos theme set`.
# Don't edit; Ghostty reads it as the theme "bromigos" (`theme = bromigos` in its config).
background = {{ terminal.background }}
foreground = {{ terminal.foreground }}
cursor-color = {{ primary }}
cursor-text = {{ background }}
selection-background = {{ primary }}
selection-foreground = {{ background }}
{% for i in range(16) -%}
palette = {{ i }}={{ terminal["color" ~ i] }}
{% endfor -%}
