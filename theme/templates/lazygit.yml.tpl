# lazygit colours: theme "{{ theme }}" ({{ meta.name }}), written by `bromigos theme set`.
# Don't edit; the theme-set hook links it to ~/.config/lazygit/bromigos.yml. lazygit has no
# include, so it reads this file through LG_CONFIG_FILE, after your own config.yml:
#   export LG_CONFIG_FILE="$HOME/.config/lazygit/config.yml,$HOME/.config/lazygit/bromigos.yml"
# Only gui.theme is here; the later file wins key by key, so the rest of config.yml stays yours.
gui:
  theme:
    activeBorderColor: ["{{ primary }}", bold]
    inactiveBorderColor: ["{{ dim }}"]
    searchingActiveBorderColor: ["{{ warn }}", bold]
    optionsTextColor: ["{{ cyan }}"]
    selectedLineBgColor: ["{{ selection }}"]
    inactiveViewSelectedLineBgColor: ["{{ panel }}"]
    cherryPickedCommitFgColor: ["{{ background }}"]
    cherryPickedCommitBgColor: ["{{ cyan }}"]
    markedBaseCommitFgColor: ["{{ background }}"]
    markedBaseCommitBgColor: ["{{ warn }}"]
    unstagedChangesColor: ["{{ danger }}"]
    defaultFgColor: ["{{ text }}"]
