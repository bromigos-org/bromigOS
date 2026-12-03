{%- set a11y = a11y if a11y is defined else {"motion": "full", "contrast": "normal"} -%}
# i3 colours: theme "{{ theme }}" ({{ meta.name }}), written by `bromigos theme set`.
# Don't edit; bromigOS's X11 session (desktop/x11/i3.conf) includes this file, and the
# theme-set hook asks a running i3 to reload it. Colours are #rrggbb.
set $bromigos_background {{ background }}
set $bromigos_panel {{ panel }}
set $bromigos_selection {{ selection }}
set $bromigos_primary {{ primary }}
set $bromigos_dim {{ dim }}
set $bromigos_text {{ text }}
set $bromigos_muted {{ muted }}
set $bromigos_warn {{ warn }}
set $bromigos_danger {{ danger }}

# class                 border             background         text               indicator          child_border
client.focused          {{ primary }} {{ selection }} {{ text }} {{ primary }} {{ primary }}
client.focused_inactive {{ dim }} {{ panel }} {{ muted }} {{ dim }} {{ dim }}
client.unfocused        {{ selection }} {{ background }} {{ muted }} {{ selection }} {{ selection }}
client.urgent           {{ warn }} {{ warn_surface }} {{ text }} {{ warn }} {{ warn }}
client.background       {{ background }}

# The bar: i3bar with i3status. Here and not in the session's own file because i3 can't use
# a variable set in an included file back in the file that includes it.
bar {
    position top
    status_command i3status
    tray_output primary
    font pango:Geist Mono 10
    colors {
        background {{ panel }}
        statusline {{ text }}
        separator {{ dim }}
        #                  border      background    text
        focused_workspace  {{ primary }} {{ selection }} {{ text }}
        active_workspace   {{ dim }} {{ panel }} {{ text }}
        inactive_workspace {{ panel }} {{ panel }} {{ muted }}
        urgent_workspace   {{ warn }} {{ panel }} {{ warn }}
    }
}
