{%- set a11y = a11y if a11y is defined else {"motion": "full", "contrast": "normal"} -%}
{#- the Ghost UI's card surfaces, as dunst.conf.tpl makes them -#}
{%- set s1 = panel | mix(white, 0.05) -%}
{%- set s2 = panel | mix(white, 0.09) -%}
{%- set s3 = panel | mix(white, 0.15) -%}
# mako colours: theme "{{ theme }}" ({{ meta.name }}), written by `bromigos theme set`.
# Don't edit; the theme-set hook links ~/.config/mako/config here when you have no mako
# config of your own (docs/theming.md). It sets only colours, so everything else is
# mako's default. Colours are #rrggbb. Only option names mako 1.8 already had: mako
# stops on a name it doesn't know, and 1.8 has no include=.
background-color={{ s1 }}
text-color={{ text }}
progress-color={{ primary }}
{%- if a11y.contrast == "high" %}
# high contrast (bromigos accessibility): a heavier, brighter border
border-size=2
border-color={{ muted }}
{%- else %}
border-color={{ s3 }}
{%- endif %}

[urgency=low]
text-color={{ muted }}
border-color={{ s2 }}
progress-color={{ dim }}

[urgency=critical]
background-color={{ danger_surface }}
text-color={{ danger_text }}
border-color={{ danger }}
progress-color={{ danger }}
