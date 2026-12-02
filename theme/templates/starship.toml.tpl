# starship prompt: theme "{{ theme }}" ({{ meta.name }}), written by `bromigos theme set`.
# Don't edit; the theme-set hook links it to ~/.config/starship.toml (or $STARSHIP_CONFIG)
# where no config of yours is there. starship has no include, so with your own config,
# copy the [palettes.bromigos] table and the `palette = "bromigos"` line into it, and
# name these colours in your styles ("bold primary").
"$schema" = "https://starship.rs/config-schema.json"
palette = "bromigos"

[palettes.bromigos]
primary = "{{ primary }}"
soft = "{{ soft }}"
dim = "{{ dim }}"
text = "{{ text }}"
muted = "{{ muted }}"
warn = "{{ warn }}"
danger = "{{ danger }}"
accent = "{{ cyan }}"

[character]
success_symbol = "[❯](bold primary)"
error_symbol = "[❯](bold danger)"
vimcmd_symbol = "[❮](bold soft)"

[username]
style_user = "bold soft"
style_root = "bold danger"

[hostname]
style = "bold dim"

[directory]
style = "bold primary"
read_only_style = "danger"

[git_branch]
style = "bold soft"

[git_commit]
style = "bold accent"

[git_state]
style = "bold warn"

[git_status]
style = "bold warn"

[cmd_duration]
style = "bold warn"

[jobs]
style = "bold accent"

[status]
style = "bold danger"

[sudo]
style = "bold warn"

[time]
style = "bold muted"

[shell]
style = "muted"
