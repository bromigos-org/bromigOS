# The lock screen can now carry a world's own overlay over the burn-in, such as Rime's frost
# creeping in (docs/theming.md, "A world's lock screen"). The layout gtklock reads,
# ~/.config/gtklock/layout.ui, is yours to edit, so it was made once and kept. This adds the
# overlay's empty box to it, only when the file still has the emblem block as bromigOS made
# it; a layout you changed is left alone (the overlay just doesn't show). The box draws
# nothing unless the theme in force asks for an overlay. No questions.
set -u
C="${XDG_CONFIG_HOME:-$HOME/.config}"
f="$C/gtklock/layout.ui"
[ -f "$f" ] || { echo "no gtklock layout yet: the next one made has the overlay"; exit 0; }
grep -q 'id="emblem-over"' "$f" && { echo "the lock screen's layout has the overlay already"; exit 0; }
python3 - "$f" <<'PY'
import os, sys
p = sys.argv[1]
s = open(p).read()
ring = """            <property name="file">@STATE@/bromigos/emblem/lock/ring.png</property>
          </object>
        </child>"""
state = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
ring = ring.replace("@STATE@", state)
if s.count(ring) != 1:
    print(f"{p}: changed by hand; kept as it is (the world's lock overlay won't show)")
    sys.exit(0)
box = ring + """
        <child type="overlay">
          <!-- empty, so it draws nothing: a world whose theme.toml has [lock] over paints it -->
          <object class="GtkBox" id="emblem-over">
            <property name="name">emblem-over</property>
          </object>
        </child>"""
tmp = p + ".tmp"
with open(tmp, "w") as fh:
    fh.write(s.replace(ring, box, 1))
os.replace(tmp, p)
print(f"{p}: the world's lock overlay added")
PY
exit 0
