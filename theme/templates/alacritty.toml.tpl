# Alacritty colours: theme "{{ theme }}" ({{ meta.name }}), written by `bromigos theme set`.
# Don't edit; the theme-set hook links it to ~/.config/alacritty/bromigos.toml, and
# alacritty.toml imports it: [general] import = ["~/.config/alacritty/bromigos.toml"]
{%- set names = ["black", "red", "green", "yellow", "blue", "magenta", "cyan", "white"] %}

[colors.primary]
background = "{{ terminal.background }}"
foreground = "{{ terminal.foreground }}"

[colors.cursor]
text = "{{ background }}"
cursor = "{{ primary }}"

[colors.selection]
text = "{{ background }}"
background = "{{ primary }}"

[colors.normal]
{% for n in names -%}
{{ n }} = "{{ terminal["color" ~ loop.index0] }}"
{% endfor %}
[colors.bright]
{% for n in names -%}
{{ n }} = "{{ terminal["color" ~ (loop.index0 + 8)] }}"
{% endfor -%}
