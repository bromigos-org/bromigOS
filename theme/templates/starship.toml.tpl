# starship prompt: theme "{{ theme }}" ({{ meta.name }}), written by `bromigos theme set`.
# Don't edit; the theme-set hook links it to ~/.config/starship.toml when nothing is
# there yet. starship reads its config at every prompt, so a new world shows at once.
# To keep a starship.toml of your own, copy the [palettes.bromigos] table below into it
# and add palette = "bromigos" at its top.
"$schema" = "https://starship.rs/config-schema.json"

palette = "bromigos"

[palettes.bromigos]
{% for name, value in palette -%}
{{ name }} = "{{ value }}"
{% endfor %}
[character]
success_symbol = "[❯](bold primary)"
error_symbol = "[❯](bold danger)"
vimcmd_symbol = "[❮](bold soft)"

[directory]
style = "bold primary"
read_only_style = "danger"

[git_branch]
style = "bold soft"

[git_commit]
style = "bold soft"

[git_state]
style = "bold warn"

[git_status]
style = "bold danger"

[cmd_duration]
style = "bold warn"

[username]
style_user = "bold warn"
style_root = "bold danger"

[hostname]
style = "bold dim"

[jobs]
style = "bold primary"

[status]
style = "bold danger"
