# foot colours: theme "{{ theme }}" ({{ meta.name }}), written by `bromigos theme set`.
# Don't edit; the theme-set hook links it to ~/.config/foot/bromigos.ini. foot.ini reads
# it with an include= line in its main section (docs/theming.md). Colours are rrggbb,
# without a "#". Only names foot 1.16 already had: a name foot doesn't know is an error.
[cursor]
color={{ background | strip }} {{ primary | strip }}

[colors]
foreground={{ terminal.foreground | strip }}
background={{ terminal.background | strip }}
selection-foreground={{ background | strip }}
selection-background={{ primary | strip }}
{% for i in range(8) -%}
regular{{ i }}={{ terminal["color" ~ i] | strip }}
{% endfor -%}
{% for i in range(8) -%}
bright{{ i }}={{ terminal["color" ~ (i + 8)] | strip }}
{% endfor -%}
