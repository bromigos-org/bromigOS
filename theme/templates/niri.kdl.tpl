// niri colours: theme "{{ theme }}" ({{ meta.name }}), written by `bromigos theme set`.
// Don't edit; the theme-set hook links it to ~/.config/niri/bromigos.kdl, and niri's
// config.kdl reads it with an include line after its own layout section
// (docs/theming.md). Only colours: whether the focus ring and the border are on, and
// their widths, stay as config.kdl sets them. Colours are #rrggbb.
layout {
    focus-ring {
        active-color "{{ primary }}"
        inactive-color "{{ selection }}"
        urgent-color "{{ warn }}"
    }
    border {
        active-color "{{ primary }}"
        inactive-color "{{ selection }}"
        urgent-color "{{ warn }}"
    }
}
