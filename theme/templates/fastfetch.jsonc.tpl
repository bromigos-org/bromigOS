// fastfetch config: theme "{{ theme }}" ({{ meta.name }}), written by `bromigos theme set`.
// Don't edit; the theme-set hook links it to ~/.config/fastfetch/config.jsonc where no
// config of yours is there. With your own config, copy the "display" and "logo" colours,
// or run `fastfetch -c ~/.local/state/bromigos/theme/current/fastfetch.jsonc`.
{
  "$schema": "https://github.com/fastfetch-cli/fastfetch/raw/dev/doc/json_schema.json",
  "logo": {
    "color": {
      "1": "{{ primary }}",
      "2": "{{ soft }}",
      "3": "{{ dim }}",
      "4": "{{ cyan }}",
      "5": "{{ warn }}",
      "6": "{{ text }}"
    }
  },
  "display": {
    "color": {
      "keys": "{{ primary }}",
      "title": "{{ primary }}",
      "output": "{{ text }}",
      "separator": "{{ dim }}"
    },
    "percent": {
      "color": {
        "green": "{{ primary }}",
        "yellow": "{{ warn }}",
        "red": "{{ danger }}"
      }
    },
    "bar": {
      "color": {
        "elapsed": "{{ primary }}",
        "total": "{{ dim }}",
        "border": "{{ dim }}"
      }
    }
  },
  "modules": [
    "title",
    "separator",
    "os",
    "host",
    "kernel",
    "uptime",
    "packages",
    "shell",
    "display",
    "de",
    "wm",
    "wmtheme",
    "theme",
    "icons",
    "font",
    "cursor",
    "terminal",
    "terminalfont",
    "cpu",
    "gpu",
    "memory",
    "swap",
    "disk",
    "localip",
    "battery",
    "poweradapter",
    "locale",
    "break",
    "colors"
  ]
}
