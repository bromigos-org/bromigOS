# lazygit gets the world's colours (package bromigos-desktop):
# /usr/share/bromigos/default/zsh/lazygit.sh. bromigos.zsh sources it; it is plain POSIX sh,
# so another shell can source it too. Don't edit; updates replace it.
#
# lazygit has no include: it reads the world's colours (bromigos.yml, the apps hook's link)
# only when LG_CONFIG_FILE lists them after your config.yml, and a later file wins key by
# key. A value you set yourself (even empty) is kept. lazygit won't start when a listed
# file is missing, so list them only when both exist, and only when ~/.config/lazygit is
# where lazygit reads config.yml anyway (no CONFIG_DIR, no older jesseduffield folder).
# To keep your own colours, put `unset LG_CONFIG_FILE` after the line that sources this.
if [ -z "${LG_CONFIG_FILE+set}" ] && [ -z "${CONFIG_DIR-}" ]; then
  _bromigos_lg=${XDG_CONFIG_HOME:-$HOME/.config}
  if [ ! -e "$_bromigos_lg/jesseduffield/lazygit/config.yml" ] \
    && [ -f "$_bromigos_lg/lazygit/config.yml" ] && [ -f "$_bromigos_lg/lazygit/bromigos.yml" ]; then
    LG_CONFIG_FILE=$_bromigos_lg/lazygit/config.yml,$_bromigos_lg/lazygit/bromigos.yml
    export LG_CONFIG_FILE
  fi
  unset _bromigos_lg
fi
