"""The den's TV viewer: a private mpv, in a window or full screen, and the bridge to it."""
import collections
import json
import os
import queue
import re
import shutil
import signal
import socket
import subprocess
import tempfile
import threading
import time

from .tvlink import redact

# A server's file opens in a second or two. Past this, the direct stream isn't coming (a server
# that answers a file's headers but never its bytes), and full screen plays a transcode instead.
DIRECT_OPEN_TIMEOUT = 8.0
APP_ID = "org.bromigos.DenTVViewer"     # its window's class, for window rules (Hyprland, i3)
FALLBACK_QUALITY = "1080p"
LOG_LINES = 40                          # mpv's warnings and errors logged per file, at most
EARLY = 20.0                            # a player that dies this soon after opening would do it again
NVIDIA = "/proc/driver/nvidia/version"  # there while NVIDIA's own driver runs the card
QUIT_CODE = 4                           # tvosc.lua's exit code for BACK and Escape (mpv's own for a signal)
# What mpv says when its window was taken from it. It then ends as if someone had closed it
# (exit code 0), so its words are the only sign.
LOST = ("Error occurred on the display fd", "VK_ERROR_SURFACE_LOST", "VK_ERROR_DEVICE_LOST", "wl_display#",
        "Error opening/initializing the VO window")
CUT_OFF = 2.0                           # s: after the compositor ended it, mpv mostly quits by itself; else it hangs
PROTOCOL_ERROR = re.compile(r"^\w+#\d+: error \d+: ")      # libwayland: "wp_color_manager_v1#26: error 1: ..."


def video_args(safe=False, wayland=None, nvidia=None):
    """mpv's picture options.

    NVIDIA's driver under Wayland: with Vulkan, the driver asks the compositor for the window's
    color management while the window is still empty and never gives it back; mpv asks for its
    own at the first frame, and the compositor ends the player ("CM Surface already exists",
    mpv 0.42 with driver 620, github.com/mpv-player/mpv/issues/18868). With OpenGL only mpv
    asks. The 16-bit float surface keeps HDR and 10-bit pictures whole; decoding stays on the
    card. Every other computer: mpv's own choice.

    safe: after a player died. OpenGL, nobody asking for color management (HDR is shown as SDR),
    and only the decoders mpv trusts."""
    wayland = bool(os.environ.get("WAYLAND_DISPLAY")) if wayland is None else wayland
    nvidia = os.path.exists(NVIDIA) if nvidia is None else nvidia
    context = ["--gpu-context=wayland"] if wayland else []      # never on to the bare display (drm)
    if safe:
        return ["--vo=gpu-next,gpu", "--gpu-api=opengl", *context, "--target-colorspace-hint=no", "--hwdec=auto-safe"]
    if wayland and nvidia:
        return ["--gpu-api=opengl", *context, "--egl-output-format=rgba16f", "--hwdec=auto", "--hwdec-codecs=all"]
    return ["--hwdec=auto", "--hwdec-codecs=all"]


def is_direct(stream):
    """A server's file as it is (not a transcode, a bump, YouTube or a local file)."""
    return bool(stream and stream.get("adapter") and stream.get("quality") == "direct")


class Session:
    def __init__(self, tv, screen, stream, extra=None, mode="full"):
        self.tv, self.screen = tv, screen
        self.mode = mode                    # "window" or "full": as it is now, whoever changed it
        self.folder = tempfile.mkdtemp(prefix="bromigos-tv-full-", dir=os.environ.get("XDG_RUNTIME_DIR") or None)
        self.sock_path = os.path.join(self.folder, "mpv.sock")
        self.palette_path = os.path.join(self.folder, "palette.json")
        self.conf_path = os.path.join(self.folder, "stream.conf")
        self.stream = stream
        self.messages = queue.Queue()
        self.connection = None
        self.stopped = threading.Event()
        self.version = None
        self.volume = tv.screens[screen]["volume"]
        self.muted = False
        self.position = None                # mpv's last time-pos in this file
        self.safe = bool(getattr(tv, "full_safe", False))   # a player died here before: straight to safe mode
        self.restarted = False              # the one second chance, used
        self.asked = False                  # closed on purpose (close(), or nothing on)
        self.over = threading.Event()       # ended for good: no player, and none coming
        self.fatal = None                   # what mpv said as its window was taken from it
        self.cut_at = None                  # when the compositor ended its connection: it can't come back
        self.lock = threading.Lock()
        self.extra = list(extra or [])
        self.bump = None                    # the bump playing between two items, if any
        self.track_sel = tv.full_tracks(screen) if hasattr(tv, "full_tracks") else {}
        self.track_list = []                # mpv's, observed
        self.subs_added = set()             # subtitle addresses added to this file
        self.quality = None                 # the server quality asked for (None: [tv] fullscreen_quality)
        self.loaded = False                 # the file playing opened (a file-loaded, or a time)
        self.switching = False              # a loadfile sent, its start-file not seen yet
        self.opened_at = time.monotonic()
        self.errors = collections.deque(maxlen=8)   # mpv's last errors, redacted
        self.logged = 0
        self.refresh_palette()
        self._write_conf()
        try:
            self._spawn()
        except OSError:
            shutil.rmtree(self.folder, ignore_errors=True)
            raise
        self.thread = threading.Thread(target=self._loop, daemon=True, name="den-tv-full")
        self.thread.start()

    def _write_conf(self):
        """The stream's headers (its key) and the lab's CA, in a file only this user can read."""
        with open(self.conf_path, "w") as f:
            os.chmod(self.conf_path, 0o600)
            for k, v in (self.stream.get("headers") or {}).items():
                val = f"{k}: {v}"
                f.write(f"http-header-fields-append=%{len(val.encode())}%{val}\n")
            ca = self.tv._tls_ca()
            if ca:
                f.write(f"tls-ca-file={ca}\ntls-verify=yes\n")

    def _spawn(self):
        """Start mpv on self.stream, and the thread that reads what it says."""
        tv, screen, stream = self.tv, self.screen, self.stream
        script = os.path.join(os.path.dirname(__file__), "tvosc.lua")
        opts = f"bromigos-tv-screen={screen},bromigos-tv-palette={self.palette_path}"
        args = ["mpv", "--no-config", "--load-scripts=no", "--osc=no", "--idle=yes",
                "--fs" if self.mode == "full" else "--fs=no", "--force-window=immediate",
                f"--wayland-app-id={APP_ID}", f"--x11-name={APP_ID}",
                # A window: a comfortable size to start with, then the size you give it, whatever
                # plays next. The picture keeps its shape inside it.
                "--autofit=960x540", "--auto-window-resize=no", "--volume-max=100", f"--volume={self.volume}",
                *video_args(self.safe), "--audio-client-name=bromigOS den TV",
                "--msg-level=all=warn",          # its warnings and errors, to live.log (never its addresses)
                f"--title={stream['title']} · bromigOS den TV", f"--force-media-title={stream['title']}",
                f"--include={self.conf_path}", f"--input-ipc-server={self.sock_path}",
                f"--script={script}", f"--script-opts={opts}"]
        if self.muted: args.append("--mute=yes")
        if stream.get("ytdl_format"): args.append(f"--ytdl-format={stream['ytdl_format']}")
        if getattr(tv, "held", None) and tv.held(screen): args.append("--pause=yes")    # the remote's pause holds here too
        if stream.get("start") is not None: args.append(f"--start={stream['start'] + (0.0 if screen in tv.overrides else .6):.2f}")
        args.extend(self.extra)
        args.append(stream["url"])
        self.fatal, self.cut_at, self.position = None, None, None
        self.spawned_at = time.monotonic()
        # mpv writes its messages to stdout when that isn't a terminal.
        self.proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     start_new_session=True, text=True, errors="replace")
        self.reader = threading.Thread(target=self._read_errors, args=(self.proc,), daemon=True, name="den-tv-full-log")
        self.reader.start()

    def log(self, text):
        log = getattr(self.tv, "log", None)
        if log:
            log(text)

    def poll(self):
        """None while it plays, a restart included; then the player's exit code."""
        if not self.over.is_set():
            return None
        code = self.proc.poll()
        return 0 if code is None else code

    def settle(self, timeout=1.5):
        """A player on its way out: wait until it's gone, or up again in safe mode. A click right
        after closing it opens a new one, at the right moment, and isn't lost on the old one."""
        end = time.monotonic() + timeout
        while (not self.over.is_set() and (self.asked or self.proc.poll() is not None)
               and time.monotonic() < end):
            self.over.wait(.02)

    def _read_errors(self, proc):
        """mpv's warnings and errors, with every address and key taken out: to live.log, and
        the last ones kept to say on the player why it isn't playing."""
        try:
            for line in proc.stdout:
                text = redact(line.strip())[:200]
                if not text:
                    continue
                self.errors.append(text)
                if self.cut_at is None and (PROTOCOL_ERROR.match(text) or "Error occurred on the display fd" in text):
                    self.cut_at = time.monotonic()
                if PROTOCOL_ERROR.match(text) or any(w in text for w in LOST):
                    # The compositor's own words name the fault; what follows is its echo.
                    if self.fatal is None or (PROTOCOL_ERROR.match(text) and not PROTOCOL_ERROR.match(self.fatal)):
                        self.fatal = text
                if self.logged < LOG_LINES:
                    self.logged += 1
                    self.log(f"tv: viewer: mpv: {text}")
        except (OSError, ValueError):
            pass
        finally:
            try: proc.stdout.close()
            except OSError: pass

    def why(self, fallback=""):
        """The first thing mpv said went wrong with this file (yt-dlp's guess after it is noise)."""
        if not self.errors:
            self.stopped.wait(.3)                           # its line may be a moment behind the event
        said = [e for e in self.errors if not e.startswith("[ytdl_hook]")] or list(self.errors)
        return said[0] if said else fallback

    def _mode_is(self, mode):
        """mpv went to a window or full screen, by its button or the desktop's own key (its first
        word, the way it was opened, is no choice)."""
        if mode == self.mode:
            return
        self.mode = mode
        changed = getattr(self.tv, "viewer_changed", None)
        if changed:
            changed(mode)

    def _loading(self):
        """A new file is on its way: the last one's end-file isn't this one's."""
        self.loaded = False
        self.switching = True
        self.opened_at = time.monotonic()
        self.errors.clear()
        self.logged = 0

    def _fall_back(self, why, mpv_said=True):
        """The server's file didn't play: the same moment as a transcode, for the rest of the session."""
        reason = self.why(why) if mpv_said else why
        self.log(f"tv: viewer: the direct stream of {self.stream.get('title')} didn't play ({reason}); "
                 f"a {FALLBACK_QUALITY} transcode instead")
        self.quality = FALLBACK_QUALITY
        self._retune()
        self.send("show-text", f"Direct play failed: {reason}\nPlaying a {FALLBACK_QUALITY} transcode", 6000)

    def _failed(self, why):
        """Nothing more to try: say why on the player, not a black screen at 00:00."""
        reason = self.why(why)
        self.log(f"tv: viewer: can't play {self.stream.get('title')}: {reason}")
        self.send("show-text", f"Can't play this: {reason}", 30000)

    def _watch(self):
        if self.loaded or self.switching or self.bump is not None or self.quality is not None:
            return
        if is_direct(self.stream) and time.monotonic() - self.opened_at > DIRECT_OPEN_TIMEOUT:
            self._fall_back(f"nothing from the server in {DIRECT_OPEN_TIMEOUT:.0f} s", mpv_said=False)

    def refresh_palette(self):
        from . import glkit
        version = glkit.T.version(0.0)
        if version == self.version: return
        self.version = version
        colors = {k: "".join(f"{round(v * 255):02X}" for v in glkit.col(k)[:3])
                  for k in ("phosphor", "panel", "soft", "dim")}
        colors["reduced"] = self.tv.motion != "full"
        temp = self.palette_path + ".new"
        with open(temp, "w") as f:
            json.dump(colors, f)
        os.replace(temp, self.palette_path)

    def send(self, *command):
        self.messages.put(list(command))

    def show(self, mode):
        """In a window or full screen, the same player: nothing of what plays changes."""
        self.mode = mode
        self.send("set_property", "fullscreen", mode == "full")

    def sound(self, volume, on):
        self.send("set_property", "mute", not on)
        self.send("set_property", "volume", volume)

    def retune(self):
        self.messages.put("retune")

    def tracks(self, sel):
        """The den's choice of audio track and subtitles (live/live/tvtracks.py full_tracks)."""
        self.track_sel = dict(sel or {})
        self.messages.put("tracks")

    def _apply_tracks(self):
        sel, tl = self.track_sel, self.track_list
        if not sel or not tl:
            return

        def by(kind, ff=None, mpv=None):
            for t in tl:
                if t.get("type") == kind and not t.get("external") and (
                        (ff is not None and t.get("ff-index") == ff) or (mpv is not None and t.get("id") == mpv)):
                    return t
            return None
        a = by("audio", ff=sel.get("audio_index"), mpv=sel.get("mpv_audio"))
        if a and not a.get("selected"):
            self.send("set_property", "aid", a["id"])
        if sel.get("subs_off"):
            self.send("set_property", "sid", "no")
            return
        url = sel.get("sub_url")
        if url:
            hit = next((t for t in tl if t.get("type") == "sub" and t.get("external-filename") == url), None)
            if hit:
                if not hit.get("selected"):
                    self.send("set_property", "sid", hit["id"])
            elif url not in self.subs_added:
                self.subs_added.add(url)
                self.send("sub-add", url, "select", sel.get("sub_label") or "", "")
            return
        sub = by("sub", ff=sel.get("sub_index"), mpv=sel.get("mpv_sub"))
        if sub and not sub.get("selected"):
            self.send("set_property", "sid", sub["id"])

    def _stop_stream(self):
        a = self.stream.get("adapter")
        if a:
            try: a.video_stop(self.stream)
            except Exception: pass

    def _play_bump(self, bump):
        """A bump between two items: its clip from the pack (a local file, silent), its caption
        on mpv's OSD."""
        self.bump = bump
        self._loading()
        self.send("set_property", "force-media-title", bump.caption or "Den TV")
        self.send("loadfile", bump.path, "replace", -1, {"start": "0"})
        if bump.caption:
            self.send("expand-properties", "show-text", bump.caption, int(max(1.0, bump.seconds - 1.5) * 1000))

    def _retune(self):
        self.bump = None
        n, ch = self.tv.channel(self.screen)
        slot = self.tv.slot(ch)
        if self.quality:
            stream = self.tv.stream(ch, slot, full=True, screen=self.screen, quality=self.quality)
        else:
            stream = self.tv.stream(ch, slot, full=True, screen=self.screen)
        if not stream:
            self.asked = True
            self.send("quit")
            return
        self._stop_stream()
        self.stream = stream
        self.send("set_property", "http-header-fields", [f"{k}: {v}" for k, v in stream.get("headers", {}).items()])
        self.send("set_property", "force-media-title", stream["title"])
        self.send("set_property", "ytdl-format", stream.get("ytdl_format") or "")
        options = {"start": str(stream.get("start") or 0)}
        self._loading()
        self.send("loadfile", stream["url"], "replace", -1, options)

    def _event(self, event):
        if event.get("event") == "start-file":
            self.switching = False
        if event.get("event") == "file-loaded":
            self.subs_added = set()
            self.loaded = not self.switching
        if (event.get("event") == "property-change" and event.get("name") == "time-pos"
                and event.get("data") is not None and not self.switching):
            self.loaded = True
            self.position = float(event["data"])
        if event.get("event") == "property-change" and event.get("name") == "track-list":
            self.track_list = event.get("data") or []
            self._apply_tracks()
        if event.get("event") == "property-change":
            if event.get("name") == "time-pos" and self.screen in self.tv.overrides and event.get("data") is not None:
                self.tv.overrides[self.screen]["full_position"] = float(event["data"])

            if event.get("name") == "fullscreen" and event.get("data") is not None and self.proc.poll() is None:
                self._mode_is("full" if event["data"] else "window")
            if event.get("name") == "volume": self.volume = max(0, min(100, round(event.get("data") or 0)))
            if event.get("name") == "mute": self.muted = bool(event.get("data"))
            if event.get("name") in ("volume", "mute"):
                state = self.tv.screens[self.screen]
                if state["volume"] != self.volume or state["sound"] == self.muted:
                    # Updating the shared state also updates the den's OSD, without echoing IPC.
                    self.tv.set_sound(self.screen, on=(not self.muted if event["name"] == "mute" else state["sound"]),
                                      volume=self.volume, from_full=True)
        if event.get("event") == "end-file" and self.switching:
            return                                          # the file it replaces
        if event.get("event") == "end-file" and event.get("reason") == "error":
            why = event.get("file_error") or "it didn't open"
            if is_direct(self.stream) and self.quality is None and self.bump is None:
                self._fall_back(why)
            else:
                self._failed(why)
            return
        if event.get("event") == "end-file" and event.get("reason") == "eof":
            if self.bump is not None:                       # the bump's over: the channel's next item
                self.bump = None
                self.retune()
                return
            if self.screen not in self.tv.overrides:        # a channel's item ended: a bump first, when one's due
                bump = self.tv.full_bump(self.screen)
                if bump is not None:
                    self._play_bump(bump)
                    return
            self.tv.overrides.pop(self.screen, None)
            self.tv.feedback(self.screen, "BACK TO CHANNEL")
            self.retune()

    def _died(self):
        """The player ended and nobody closed it: what it said, or its exit code. None: closed."""
        code = self.proc.poll()
        self.reader.join(2)                                 # its last words
        if self.asked or code == QUIT_CODE:
            return None
        if self.fatal == "it stopped answering":
            return self.fatal
        if self.fatal:
            return "the desktop closed its window" if PROTOCOL_ERROR.match(self.fatal) else "it lost its window"
        if code in (None, -signal.SIGTERM, -signal.SIGKILL):    # ended from outside, on purpose
            return None
        if code:
            return f"it crashed ({signal.Signals(-code).name})" if code < 0 else f"it stopped with code {code}"
        return None

    def _said(self):
        return f": {self.fatal}" if self.fatal else ""

    def _again(self):
        """After the player ended: once, the same moment in safe mode. True: it plays again."""
        why = self._died()
        if why is None:
            return False
        early = time.monotonic() - self.spawned_at < EARLY
        if self.restarted or self.safe:
            self._gave_up(why)
            return False
        self.restarted = self.safe = True
        if early:
            self.tv.full_safe = True                        # the next one opens in safe mode at once
        self.log(f"tv: viewer: the player closed by itself ({why}{self._said()}); once more in safe mode")
        try:
            self._same_moment()
            with self.lock:
                if self.asked:
                    return False
                self._write_conf()
                try: os.remove(self.sock_path)
                except FileNotFoundError: pass
                self.bump = None
                self._loading()
                self.switching = False                      # the file comes with the command line
                self.subs_added, self.track_list = set(), []
                self._drop_stale()
                self._spawn()
        except Exception as e:                              # noqa: BLE001 (a server gone, mpv gone)
            self.log(f"tv: viewer: {type(e).__name__}: {redact(e)}")
            self._gave_up("it didn't start again")
            return False
        self.send("show-text", "The player closed by itself. Safe mode: no HDR", 5000)
        return True

    def _drop_stale(self):
        """Commands about the dead player's file go; the den's own (sound, pause, tracks) stay."""
        kept = []
        while not self.messages.empty():
            cmd = self.messages.get_nowait()
            if cmd in ("retune", "tracks") or (cmd[0] == "set_property" and cmd[1] in ("mute", "volume", "pause")):
                kept.append(cmd)
        for cmd in kept:
            self.messages.put(cmd)

    def _same_moment(self):
        """A fresh stream at the moment the player died."""
        override = self.tv.overrides.get(self.screen)
        if override and "full_position" in override:
            override["offset"] = override["full_position"]
        ch = self.tv.channel(self.screen)[1]
        slot = self.tv.slot(ch)
        more = {"quality": self.quality} if self.quality else {}
        stream = self.tv.stream(ch, slot, full=True, screen=self.screen, **more)
        if stream:
            self._stop_stream()
            self.stream = stream
        elif self.position is not None:
            self.stream = dict(self.stream, start=self.position)

    def _gave_up(self, why):
        """No player at all: the TV in the den says so."""
        self.log(f"tv: viewer: the player closed by itself, in safe mode too: {why}{self._said()}")
        failed = getattr(self.tv, "full_failed", None)
        if failed:
            failed(self.screen, why)

    def _loop(self):
        try:
            while True:
                self._talk()
                self._ended()
                if not self._again():
                    break
        except Exception as e:                              # noqa: BLE001
            self.log(f"tv: viewer: {type(e).__name__}: {redact(e)}")
        finally:
            self.connection = None
            override = self.tv.overrides.get(self.screen)
            if override and "full_position" in override:
                override["offset"] = override.pop("full_position")
                self.tv._unload(self.tv.decks[self.screen])
            self.over.set()                                 # from here the den's TV has its sound back
            # Restore the last observed volume/mute even when Escape closes mpv directly.
            state = self.tv.screens[self.screen]
            self.tv.set_sound(self.screen, on=state["sound"], volume=state["volume"], from_full=True)
            self._stop_stream()
            shutil.rmtree(self.folder, ignore_errors=True)

    def _cut_off(self):
        """The compositor ended it a while ago and it's still here: hung, with no window."""
        return self.cut_at is not None and time.monotonic() - self.cut_at > CUT_OFF

    def _ended(self):
        """mpv closes its socket a moment before it's gone. One that hangs is ended: it has no
        window, or nobody can reach it any more."""
        try:
            self.proc.wait(.1 if self._cut_off() else 5)
        except subprocess.TimeoutExpired:
            self.log("tv: viewer: the player hangs; ending it")
            if not self.asked and not self.fatal:
                self.fatal = "it stopped answering"
            self.proc.kill()
            self.proc.wait()

    def _talk(self):
        """Until this mpv ends: the den's commands to it, its events back."""
        proc = self.proc
        try:
            deadline = time.monotonic() + 15                # a busy computer takes its time
            while (not os.path.exists(self.sock_path) and proc.poll() is None and not self._cut_off()
                   and time.monotonic() < deadline):
                self.stopped.wait(.05)
            if not os.path.exists(self.sock_path): return
            with socket.socket(socket.AF_UNIX) as conn:
                self.connection = conn
                conn.settimeout(.2)
                while True:                                 # the socket is there a moment before it answers
                    try:
                        conn.connect(self.sock_path)
                        break
                    except ConnectionRefusedError:
                        if proc.poll() is not None or time.monotonic() > deadline: return
                        self.stopped.wait(.05)
                for i, name in enumerate(("volume", "mute", "time-pos", "track-list", "fullscreen")):
                    self.send("observe_property", i, name)
                pending = b""
                while proc.poll() is None and not self.stopped.is_set() and not self._cut_off():
                    self.refresh_palette()
                    self._watch()
                    while not self.messages.empty():
                        cmd = self.messages.get_nowait()
                        if cmd == "retune":
                            self._retune(); continue
                        if cmd == "tracks":
                            self._apply_tracks(); continue
                        conn.sendall(json.dumps(dict(command=cmd)).encode() + b"\n")
                    try:
                        data = conn.recv(65536)
                        if not data: break
                        pending += data
                        while b"\n" in pending:
                            line, pending = pending.split(b"\n", 1)
                            try: self._event(json.loads(line))
                            except (ValueError, TypeError): pass
                    except socket.timeout: pass
        except (OSError, ValueError, KeyError):
            pass

    def close(self):
        with self.lock:                                     # not between a player's end and its second start
            self.asked = True
        self.send("quit")
        if self.proc.poll() is None:
            try: self.proc.terminate()
            except OSError: pass
