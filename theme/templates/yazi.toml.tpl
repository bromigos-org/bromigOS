# yazi colours: theme "{{ theme }}" ({{ meta.name }}), written by `bromigos theme set`.
# Don't edit; the theme-set hook links it to
# ~/.config/yazi/flavors/bromigos.yazi/flavor.toml, and yazi reads it as the flavor
# "bromigos" (in yazi's theme.toml: [flavor] dark = "bromigos" and light = "bromigos").
# Only colours: yazi's own symbols, icons and layout stay as they are.

[mgr]
cwd = { fg = "{{ cyan }}" }
find_keyword = { fg = "{{ warn }}", bold = true, italic = true, underline = true }
find_position = { fg = "{{ terminal.color5 }}", bold = true, italic = true }
symlink_target = { fg = "{{ muted }}", italic = true }
marker_copied = { fg = "{{ primary }}", bg = "{{ primary }}" }
marker_cut = { fg = "{{ danger }}", bg = "{{ danger }}" }
marker_marked = { fg = "{{ cyan }}", bg = "{{ cyan }}" }
marker_selected = { fg = "{{ warn }}", bg = "{{ warn }}" }
count_copied = { fg = "{{ background }}", bg = "{{ primary }}" }
count_cut = { fg = "{{ background }}", bg = "{{ danger }}" }
count_selected = { fg = "{{ background }}", bg = "{{ warn }}" }
border_style = { fg = "{{ dim }}" }

[tabs]
active = { fg = "{{ background }}", bg = "{{ primary }}", bold = true }
inactive = { fg = "{{ primary }}", bg = "{{ selection }}" }

[mode]
normal_main = { fg = "{{ background }}", bg = "{{ primary }}", bold = true }
normal_alt = { fg = "{{ primary }}", bg = "{{ selection }}" }
select_main = { fg = "{{ background }}", bg = "{{ danger }}", bold = true }
select_alt = { fg = "{{ danger }}", bg = "{{ selection }}" }
unset_main = { fg = "{{ background }}", bg = "{{ warn }}", bold = true }
unset_alt = { fg = "{{ warn }}", bg = "{{ selection }}" }

[indicator]
parent = { fg = "{{ soft }}", bg = "{{ selection }}" }
current = { fg = "{{ primary }}", bg = "{{ selection }}", bold = true }
preview = { fg = "{{ soft }}", underline = true }

[status]
overall = { fg = "{{ text }}", bg = "{{ panel }}" }
perm_sep = { fg = "{{ faint }}" }
perm_type = { fg = "{{ primary }}" }
perm_read = { fg = "{{ warn }}" }
perm_write = { fg = "{{ danger }}" }
perm_exec = { fg = "{{ cyan }}" }
progress_label = { fg = "{{ text }}", bold = true }
progress_normal = { fg = "{{ primary }}", bg = "{{ selection }}" }
progress_error = { fg = "{{ danger }}", bg = "{{ selection }}" }

[which]
mask = { bg = "{{ void }}" }
cand = { fg = "{{ cyan }}" }
rest = { fg = "{{ muted }}" }
desc = { fg = "{{ soft }}" }
separator_style = { fg = "{{ faint }}" }

[confirm]
border = { fg = "{{ primary }}" }
title = { fg = "{{ primary }}" }
body = { fg = "{{ text }}" }
list = { fg = "{{ text }}" }
btn_yes = { fg = "{{ background }}", bg = "{{ primary }}" }
btn_no = { fg = "{{ muted }}" }

[spot]
border = { fg = "{{ primary }}" }
title = { fg = "{{ primary }}" }
tbl_col = { fg = "{{ primary }}" }
tbl_cell = { fg = "{{ warn }}", reversed = true }

[notify]
title_info = { fg = "{{ primary }}" }
title_warn = { fg = "{{ warn }}" }
title_error = { fg = "{{ danger }}" }

[pick]
border = { fg = "{{ primary }}" }
active = { fg = "{{ primary }}", bold = true }
inactive = { fg = "{{ text }}" }

[input]
border = { fg = "{{ primary }}" }
title = { fg = "{{ primary }}" }
value = { fg = "{{ text }}" }
selected = { bg = "{{ selection }}" }

[cmp]
border = { fg = "{{ primary }}" }
active = { fg = "{{ primary }}", bg = "{{ selection }}" }
inactive = { fg = "{{ text }}" }

[tasks]
border = { fg = "{{ primary }}" }
title = { fg = "{{ primary }}" }
hovered = { fg = "{{ primary }}", bold = true }

[help]
on = { fg = "{{ cyan }}" }
run = { fg = "{{ gold }}" }
desc = { fg = "{{ text }}" }
hovered = { bg = "{{ selection }}", bold = true }
footer = { fg = "{{ background }}", bg = "{{ soft }}" }

# The file colours, in the terminal palette yazi's own rules use. A flavor's rules replace
# yazi's, so the list ends with the same fallbacks.
[filetype]
rules = [
    { mime = "image/*", fg = "{{ terminal.color3 }}" },
    { mime = "{audio,video}/*", fg = "{{ terminal.color5 }}" },
    { mime = "application/{zip,rar,7z*,tar,gzip,xz,zstd,bzip*,lzma,compress,archive,cpio,arj,xar,ms-cab*}", fg = "{{ terminal.color1 }}" },
    { mime = "application/{pdf,doc,rtf}", fg = "{{ terminal.color6 }}" },
    { mime = "vfs/{absent,stale}", fg = "{{ faint }}" },
    { url = "*", is = "orphan", bg = "{{ danger_surface }}" },
    { url = "*", is = "exec", fg = "{{ terminal.color2 }}" },
    { url = "*", is = "dummy", bg = "{{ danger_surface }}" },
    { url = "*/", is = "dummy", bg = "{{ danger_surface }}" },
    { url = "*/", fg = "{{ terminal.color4 }}" },
]
