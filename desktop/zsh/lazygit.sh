# lazygit gets the world's colours (package bromigos-desktop):
# /usr/share/bromigos/default/zsh/lazygit.sh. bromigos.zsh sources it; it is plain POSIX sh,
# so another shell can source it too. Don't edit; updates replace it.
#
# lazygit has no include: it reads the world's colours (bromigos.yml, the apps hook's link)
# only when LG_CONFIG_FILE lists them after your config.yml, and a later file wins key by
# key. A value you set yourself (even empty) is kept. lazygit won't start when a listed
# file is missing, and it splits the list at every comma, so list them only when both exist
# and the folder has no comma. Only when ~/.config/lazygit is where lazygit reads config.yml
# anyway, too: no CONFIG_DIR, no older jesseduffield/lazygit/config.yml in XDG_CONFIG_HOME
# (one folder) or XDG_CONFIG_DIRS (a colon list, /etc/xdg when unset), which lazygit reads first.
# To keep your own colours, put `unset LG_CONFIG_FILE` after the line that sources this.
if [ -z "${LG_CONFIG_FILE+set}" ] && [ -z "${CONFIG_DIR-}" ]; then
  _bromigos_lg=${XDG_CONFIG_HOME:-$HOME/.config}
  _bromigos_lg_skip=
  case $_bromigos_lg in *,*) _bromigos_lg_skip=1 ;; esac
  # the config home is one folder, even with a colon in it; only XDG_CONFIG_DIRS is a list
  if [ -e "$_bromigos_lg/jesseduffield/lazygit/config.yml" ]; then
    _bromigos_lg_skip=1
  fi
  _bromigos_lg_dirs=${XDG_CONFIG_DIRS:-/etc/xdg}:
  while [ -n "$_bromigos_lg_dirs" ]; do
    _bromigos_lg_dir=${_bromigos_lg_dirs%%:*}
    _bromigos_lg_dirs=${_bromigos_lg_dirs#*:}
    if [ -n "$_bromigos_lg_dir" ] && [ -e "$_bromigos_lg_dir/jesseduffield/lazygit/config.yml" ]; then
      _bromigos_lg_skip=1
    fi
  done
  if [ -z "$_bromigos_lg_skip" ] \
    && [ -f "$_bromigos_lg/lazygit/config.yml" ] && [ -f "$_bromigos_lg/lazygit/bromigos.yml" ]; then
    LG_CONFIG_FILE=$_bromigos_lg/lazygit/config.yml,$_bromigos_lg/lazygit/bromigos.yml
    export LG_CONFIG_FILE
  fi
  unset _bromigos_lg _bromigos_lg_skip _bromigos_lg_dirs _bromigos_lg_dir
fi
