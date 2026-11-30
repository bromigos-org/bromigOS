# hyprlock colours: theme "{{ theme }}" ({{ meta.name }}), written by `bromigos theme set`.
# Don't edit. hyprlang variables for the fallback lock screen, in the forms of
# desktop/hypr/hyprlock.conf, which sources this file over the Wick's colours.
$void = rgb({{ void | strip }})
$panel = rgba({{ panel | strip }}ee)
$phosphor = rgb({{ primary | strip }})
$soft = rgb({{ soft | strip }})
$dim = rgb({{ dim | strip }})
$amber = rgb({{ warn | strip }})
$danger = rgb({{ danger | strip }})
# the clock's glow, and the quiet sign-off line
$glow = rgba({{ primary | strip }}55)
$faint = rgba({{ dim | strip }}99)
