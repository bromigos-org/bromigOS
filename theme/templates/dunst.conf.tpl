{%- set a11y = a11y if a11y is defined else {"motion": "full", "contrast": "normal"} -%}
{#- the Ghost UI's tokens, as bromigos_ghostui.tokens() makes them (docs/DRIFTGLASS.md, "Shape and type") -#}
{%- set s1 = panel | mix(white, 0.05) -%}
{%- set s2 = panel | mix(white, 0.09) -%}
{%- set s3 = panel | mix(white, 0.15) -%}
{%- set canvas = background | mix(white, 0.025) -%}
{%- set amber_tint = canvas | mix(warn, 0.10) -%}
{%- set amber_text = warn | mix(white, 0.35) -%}
# dunst colours: theme "{{ theme }}" ({{ meta.name }}), written by `bromigos theme set`.
# Don't edit; a drop-in in ~/.config/dunst/dunstrc.d/ points here. Drop-ins override
# dunstrc key by key, so the layout stays in dunstrc. The formats carry colours, so
# they live here. The cards are the Ghost UI's: s1 with a soft s3 edge, a quiet header.
[global]
    frame_color = "{{ s3 }}"
    highlight = "{{ primary }}"
{%- if a11y.contrast == "high" %}
    # high contrast (bromigos accessibility): a heavier frame, no translucency
    frame_width = 2
    frame_color = "{{ muted }}"
    transparency = 0
{%- endif %}
    format = "<span size='small' weight='500' foreground='{{ muted }}'>%a</span>\n<b>%s</b>\n%b"

[urgency_low]
    background = "{{ s1 }}"
    foreground = "{{ muted }}"
    frame_color = "{{ s2 }}"
    highlight = "{{ dim }}"

[urgency_normal]
    background = "{{ s1 }}"
    foreground = "{{ text }}"

[urgency_critical]
    background = "{{ danger_surface }}"
    foreground = "{{ danger_text }}"
    frame_color = "{{ danger }}"
    highlight = "{{ danger }}"
    format = "<span size='small' weight='600' foreground='{{ danger }}'>%a · critical</span>\n<b>%s</b>\n%b"

# capture notifications (category capture.done / capture.live)
[bromigos_capture_done]
    frame_color = "{{ primary }}"

[bromigos_capture_live]
    frame_color = "{{ warn }}"
    highlight = "{{ warn }}"
    format = "<span size='small' weight='600' foreground='{{ warn }}'>%a · live</span>\n<b>%s</b>\n%b"

# the shift's notices (app name "Shift · …"): a ghost's face, its question as the title; a
# question that needs you is amber (a decision card), never the critical red
[bromigos_shift]
    background = "{{ s1 }}"
    foreground = "{{ text }}"
    frame_color = "{{ s3 }}"
    format = "<span size='small' weight='500' foreground='{{ muted }}'>%a</span>\n<span weight='600' foreground='{{ white }}'>%s</span>\n%b"

[bromigos_shift_request]
    background = "{{ amber_tint }}"
    foreground = "{{ text }}"
    frame_color = "{{ warn }}"
    highlight = "{{ warn }}"
    format = "<span size='small' weight='500' foreground='{{ amber_text }}'>%a</span>\n<span weight='600' foreground='{{ white }}'>%s</span>\n%b"
