# WezTerm colours: theme "{{ theme }}" ({{ meta.name }}), written by `bromigos theme set`.
# Don't edit; the theme-set hook links it to ~/.config/wezterm/colors/bromigos.toml, and
# WezTerm reads it as the colour scheme "bromigos" (in wezterm.lua:
#   config.color_scheme = "bromigos").

[colors]
foreground = "{{ terminal.foreground }}"
background = "{{ terminal.background }}"
cursor_bg = "{{ primary }}"
cursor_border = "{{ primary }}"
cursor_fg = "{{ background }}"
selection_bg = "{{ primary }}"
selection_fg = "{{ background }}"
ansi = [
{%- for i in range(8) %}
    "{{ terminal["color" ~ i] }}",
{%- endfor %}
]
brights = [
{%- for i in range(8, 16) %}
    "{{ terminal["color" ~ i] }}",
{%- endfor %}
]

[metadata]
name = "bromigos"
