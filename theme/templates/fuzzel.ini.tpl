# fuzzel colours: theme "{{ theme }}" ({{ meta.name }}), written by `bromigos theme set`.
# Don't edit; the theme-set hook links it to ~/.config/fuzzel/bromigos.ini. fuzzel.ini
# reads it with an include= line in its main section (docs/theming.md). Colours are
# rrggbbaa, without a "#". Only the colour names fuzzel 1.9 already had: a name
# a fuzzel doesn't know is a config error.
[colors]
background={{ panel | strip }}ff
text={{ soft | strip }}ff
match={{ primary | strip }}ff
selection={{ selection | strip }}ff
selection-text={{ soft | strip }}ff
selection-match={{ primary | strip }}ff
border={{ dim | strip }}ff
