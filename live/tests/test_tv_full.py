"""The actual Lua controller and mpv IPC bridge, with null video/audio and a sandbox palette."""
import json
import os
import shutil
import socket
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
try:
    from live import tvfull, glkit
except ImportError:
    tvfull = glkit = None


def wait(fn, timeout=6):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        value=fn()
        if value: return value
        time.sleep(.05)
    return fn()


@unittest.skipUnless(glkit is not None and shutil.which("mpv") and shutil.which("ffmpeg"), "needs PyOpenGL, mpv and ffmpeg")
class Full(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="den-full-test-");self.addCleanup(self.tmp.cleanup)
        self.patch=mock.patch.dict(os.environ,XDG_RUNTIME_DIR=self.tmp.name);self.patch.start();self.addCleanup(self.patch.stop)
        palette=self.tmp.name+"/theme.json"
        with open(palette,"w") as f: json.dump(dict(colors=glkit.T.WICK),f)
        patch=mock.patch.object(glkit.T,"PATH",palette);patch.start();self.addCleanup(patch.stop)
        self.theme=palette;glkit.T.version(0.)
        clip=self.tmp.name+"/clip.mp4"
        __import__("subprocess").run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=size=64x64:rate=1",
            "-t","30","-c:v","libx264","-preset","ultrafast",clip],check=True)
        self.tv=types.SimpleNamespace(screens={"big":dict(volume=40,sound=True)},motion="full",overrides={},
                                     _tls_ca=lambda:None,feedback=lambda *a:None)
        def changed(screen,on,volume,from_full=False): self.tv.screens[screen].update(volume=volume,sound=on)
        self.tv.set_sound=changed
        self.session=tvfull.Session(self.tv,"big",dict(url=clip,title="Test Card",headers={},start=0),
                                   extra=["--vo=null","--ao=null","--fs=no","--hwdec=no"])
        self.addCleanup(self.close_session)
        self.assertTrue(wait(lambda:os.path.exists(self.session.sock_path)))
        self.assertTrue(wait(lambda:self.query("get_property","user-data/den/controller")))

    def close_session(self):
        self.session.close()
        self.session.proc.wait(timeout=5)
        self.session.thread.join(timeout=5)
        self.assertFalse(self.session.thread.is_alive(), "the IPC worker must finish before its sandbox is removed")

    def query(self,*args):
        try:
            with socket.socket(socket.AF_UNIX) as s:
                s.settimeout(1);s.connect(self.session.sock_path)
                s.sendall(json.dumps(dict(command=list(args),request_id=31)).encode()+b"\n")
                buf=b""
                while True:
                    data=s.recv(65536)
                    if not data:return None
                    buf+=data
                    while b"\n" in buf:
                        line,buf=buf.split(b"\n",1);doc=json.loads(line)
                        if doc.get("request_id")==31:return doc.get("data",doc.get("error")=="success")
        except (OSError,ValueError):return None

    def test_hover_vertical_slider_scroll_click_and_shared_volume(self):
        state=self.query("get_property","user-data/den/controller")
        self.assertTrue(state["loaded"]);self.assertEqual(state["screen"],"big")
        # vo=null uses the controller's 1280x720 canvas. Hover the bottom-right icon.
        self.query("script-message","den-pointer","1070","692")
        self.assertTrue(wait(lambda:self.query("get_property","user-data/den/controller").get("expanded")))
        self.query("script-message","den-wheel","1")
        self.assertTrue(wait(lambda:self.tv.screens["big"]["volume"]==45))
        self.query("script-message","den-click","press")
        self.assertTrue(wait(lambda:not self.tv.screens["big"]["sound"]))
        self.query("script-message","den-pointer","1080","497")
        self.query("script-message","den-click","down")
        self.query("script-message","den-click","up")
        self.assertTrue(wait(lambda:self.tv.screens["big"]["volume"]==74))
        self.query("quit")
        self.session.thread.join(5)
        self.assertEqual(self.tv.screens["big"]["volume"],74)
        self.assertFalse(os.path.exists(self.session.folder))

    def test_window_and_full_screen_are_the_same_player(self):
        modes=[];self.tv.viewer_changed=modes.append
        self.query("set_property","volume",33);self.query("set_property","mute",True)
        self.assertTrue(wait(lambda:self.query("get_property","time-pos") is not None))
        pid,before=self.session.proc.pid,self.query("get_property","time-pos")
        self.query("script-message","den-key","F")
        self.assertTrue(wait(lambda:self.session.mode=="full" and self.query("get_property","fullscreen") is True))
        self.assertTrue(wait(lambda:self.query("get_property","user-data/den/controller").get("full")))
        self.query("script-message","den-pointer","600","300")
        self.query("script-message","den-double")                    # a double click on the picture: back
        self.assertTrue(wait(lambda:self.session.mode=="window" and self.query("get_property","fullscreen") is False))
        self.session.show("full")                                    # the den's own command
        self.assertTrue(wait(lambda:self.query("get_property","fullscreen") is True))
        self.assertEqual(modes[-2:],["full","window"])                 # the viewer's own switches; the den knows its own
        self.assertEqual(self.session.proc.pid,pid)
        self.assertEqual((self.query("get_property","volume"),self.query("get_property","mute")),(33,True))
        self.assertGreaterEqual(self.query("get_property","time-pos"),before)

    def test_escape_leaves_full_screen_first_and_closes_only_from_the_window(self):
        self.query("script-message","den-key","F")
        self.assertTrue(wait(lambda:self.query("get_property","fullscreen") is True))
        self.query("script-message","den-key","ESC")
        self.assertTrue(wait(lambda:self.query("get_property","fullscreen") is False))
        time.sleep(.5);self.assertIsNone(self.session.poll())
        self.query("script-message","den-key","ESC")
        self.session.thread.join(8)
        self.assertEqual(self.session.poll(),tvfull.QUIT_CODE)

    def test_a_player_on_its_way_out_is_waited_for(self):
        started=time.monotonic();self.session.settle()               # one that plays: not a moment
        self.assertLess(time.monotonic()-started,.1);self.assertIsNone(self.session.poll())
        self.session.close();self.session.settle(5)
        self.assertIsNotNone(self.session.poll())

    def test_the_controllers_button_switches_and_a_double_click_on_the_controls_does_not(self):
        self.query("script-message","den-pointer","1244","692")      # the corners, bottom right (1280x720 canvas)
        self.query("script-message","den-double")
        time.sleep(.4);self.assertFalse(self.query("get_property","fullscreen"))
        self.query("script-message","den-click","press")
        self.assertTrue(wait(lambda:self.query("get_property","fullscreen") is True))

    def until_property(self,name,pred,timeout=20):
        """mpv's own word: observe `name` on one IPC connection and wait for the
        property-change event whose value satisfies `pred` (mpv sends the value at once,
        then on every change), instead of polling it: on a loaded machine the change
        arrives when mpv gets to it, and only the overall timeout bounds the wait.
        Returns the value, or None at the timeout."""
        end=time.monotonic()+timeout
        with socket.socket(socket.AF_UNIX) as s:
            s.connect(self.session.sock_path)
            s.sendall(json.dumps(dict(command=["observe_property",77,name])).encode()+b"\n")
            buf=b""
            while time.monotonic()<end:
                s.settimeout(max(.05,end-time.monotonic()))
                try: data=s.recv(65536)
                except socket.timeout: break
                if not data: break
                buf+=data
                while b"\n" in buf:
                    line,buf=buf.split(b"\n",1)
                    try: doc=json.loads(line)
                    except ValueError: continue
                    if doc.get("event")=="property-change" and doc.get("id")==77 and doc.get("data") is not None and pred(doc["data"]):
                        return doc["data"]
        return None

    def test_palette_refresh_without_restarting_mpv(self):
        pid=self.session.proc.pid
        first=self.query("get_property","user-data/den/controller")["palette"]["phosphor"]
        with open(self.theme,"w") as f: json.dump(dict(colors={"primary":"#ff7a2a"}),f)
        state=self.until_property("user-data/den/controller",lambda v:v.get("palette",{}).get("phosphor")!=first)
        self.assertIsNotNone(state,"the controller's palette never changed")
        self.assertEqual(state["palette"]["phosphor"],"FF7A2A")
        self.assertEqual(self.session.proc.pid,pid)


SECRET = "s3cr3t-den-key"


class _Server:
    """A local HTTP server that answers every request with `status`, or (None) takes it and
    never answers: a media server that sends a file's headers to HEAD but never its bytes."""

    def __init__(self, status=None):
        import threading
        self.status, self.held = status, []
        self.sock = socket.socket(); self.sock.bind(("127.0.0.1", 0)); self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try: conn, _ = self.sock.accept()
            except OSError: return
            if self.status is None:
                self.held.append(conn); continue
            try:
                conn.recv(65536)
                conn.sendall(f"HTTP/1.1 {self.status} No\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode())
            except OSError: pass
            conn.close()

    def url(self):
        return f"http://127.0.0.1:{self.port}/Videos/x/stream?static=true&api_key={SECRET}"

    def close(self):
        self.sock.close()
        for c in self.held: c.close()


@unittest.skipUnless(glkit is not None and shutil.which("mpv") and shutil.which("ffmpeg"), "needs PyOpenGL, mpv and ffmpeg")
class DirectFails(unittest.TestCase):
    """A server's file that doesn't play: a transcode at the same moment, and mpv's own error
    in the log (never the address or the key), not a black screen at 00:00."""

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="den-full-test-");self.addCleanup(self.tmp.cleanup)
        self.patch=mock.patch.dict(os.environ,XDG_RUNTIME_DIR=self.tmp.name);self.patch.start();self.addCleanup(self.patch.stop)
        palette=self.tmp.name+"/theme.json"
        with open(palette,"w") as f: json.dump(dict(colors=glkit.T.WICK),f)
        patch=mock.patch.object(glkit.T,"PATH",palette);patch.start();self.addCleanup(patch.stop)
        glkit.T.version(0.)
        self.clip=self.tmp.name+"/transcode.mp4"
        __import__("subprocess").run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=size=64x64:rate=1",
            "-t","30","-c:v","libx264","-preset","ultrafast",self.clip],check=True)
        self.lines,self.asked=[],[]
        adapter=types.SimpleNamespace(video_stop=lambda s:None)
        def stream(ch,slot,full=False,screen=None,quality=None):
            self.asked.append(quality)
            return dict(url=self.clip,title="Test Card",headers={},start=3,adapter=adapter,quality=quality or "direct")
        self.tv=types.SimpleNamespace(screens={"big":dict(volume=40,sound=True)},motion="full",overrides={},
                                     _tls_ca=lambda:None,feedback=lambda *a:None,log=self.lines.append,
                                     channel=lambda s:(1,{"key":"c"}),slot=lambda ch:object(),stream=stream,
                                     set_sound=lambda *a,**k:None)
        self.adapter=adapter

    def start(self,server,direct=True):
        self.addCleanup(server.close)
        s=dict(url=server.url(),title="Test Card",headers={"Authorization":f'MediaBrowser Token="{SECRET}"'},start=0)
        if direct: s.update(adapter=self.adapter,quality="direct")
        self.session=tvfull.Session(self.tv,"big",s,extra=["--vo=null","--ao=null","--fs=no","--hwdec=no"])
        self.addCleanup(self.close_session)

    def close_session(self):
        self.session.close()
        self.session.proc.wait(timeout=5)
        self.session.thread.join(timeout=5)

    def path(self):
        try:
            with socket.socket(socket.AF_UNIX) as s:
                s.settimeout(1);s.connect(self.session.sock_path)
                s.sendall(json.dumps(dict(command=["get_property","path"],request_id=7)).encode()+b"\n")
                buf=b""
                while True:
                    data=s.recv(65536)
                    if not data:return None
                    buf+=data
                    while b"\n" in buf:
                        line,buf=buf.split(b"\n",1);doc=json.loads(line)
                        if doc.get("request_id")==7:return doc.get("data")
        except (OSError,ValueError):return None

    def assert_no_secret(self):
        for line in self.lines:
            self.assertNotIn(SECRET,line);self.assertNotIn("127.0.0.1",line)

    def test_a_file_that_never_comes_falls_back_to_a_transcode(self):
        with mock.patch.object(tvfull,"DIRECT_OPEN_TIMEOUT",1.5):
            self.start(_Server(None))
            self.assertTrue(wait(lambda:self.path()==self.clip,timeout=12),self.lines)
        self.assertEqual(self.asked,[tvfull.FALLBACK_QUALITY])
        self.assertTrue(any("didn't play (nothing from the server" in l for l in self.lines),self.lines)
        self.assert_no_secret()

    def test_a_refused_file_falls_back_at_once_and_logs_mpvs_error(self):
        self.start(_Server(403))
        self.assertTrue(wait(lambda:self.path()==self.clip,timeout=8),self.lines)
        self.assertTrue(any(l.startswith("tv: viewer: mpv:") and "403" in l for l in self.lines),self.lines)
        self.assertTrue(any("a 1080p transcode instead" in l for l in self.lines),self.lines)
        self.assert_no_secret()

    def test_nothing_left_to_try_says_why(self):
        self.start(_Server(403),direct=False)
        self.assertTrue(wait(lambda:any(l.startswith("tv: viewer: can't play Test Card") for l in self.lines),timeout=8),self.lines)
        self.assertEqual(self.asked,[])
        self.assert_no_secret()


CM_ERROR = "wp_color_manager_v1#26: error 1: CM Surface already exists"
# mpv as it ends when the compositor closes its window: the error on stderr, its socket gone, exit code 0.
STAND_IN = """#!{python}
import json, os, socket, sys, time
here = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
with open(os.path.join(here, "runs"), "a") as f: f.write(json.dumps(args) + "\\n")
if os.path.exists(os.path.join(here, "well")) and "--target-colorspace-hint=no" in args:
    os.execv({mpv!r}, ["mpv", *args])
path = next(a.split("=", 1)[1] for a in args if a.startswith("--input-ipc-server="))
s = socket.socket(socket.AF_UNIX); s.bind(path); s.listen(1)
c, _ = s.accept()
for name, value in (("time-pos", 95.5), ("volume", 30), ("mute", True)):
    c.sendall(json.dumps(dict(event="property-change", name=name, data=value)).encode() + b"\\n")
time.sleep(.4)
how = open(os.path.join(here, "how")).read()
if how in ("lost", "hang"): print({error!r}, file=sys.stderr, flush=True)
if how == "hang": time.sleep(60)
if how == "segv": os.kill(os.getpid(), 11)
sys.exit(4 if how == "back" else 0)
"""


@unittest.skipUnless(glkit is not None and shutil.which("mpv") and shutil.which("ffmpeg"), "needs PyOpenGL, mpv and ffmpeg")
class PlayerDies(unittest.TestCase):
    """A player the compositor closes: once more in safe mode at the same moment, and only once."""

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="den-full-test-");self.addCleanup(self.tmp.cleanup)
        self.bin=self.tmp.name+"/bin";os.mkdir(self.bin)
        with open(self.bin+"/mpv","w") as f:
            f.write(STAND_IN.format(python=sys.executable,mpv=shutil.which("mpv"),error=CM_ERROR))
        os.chmod(self.bin+"/mpv",0o755)
        self.patch=mock.patch.dict(os.environ,XDG_RUNTIME_DIR=self.tmp.name,PATH=self.bin+":"+os.environ["PATH"])
        palette=self.tmp.name+"/theme.json"
        with open(palette,"w") as f: json.dump(dict(colors=glkit.T.WICK),f)
        patch=mock.patch.object(glkit.T,"PATH",palette);patch.start();self.addCleanup(patch.stop)
        glkit.T.version(0.)
        self.clip=self.tmp.name+"/clip.mp4"
        __import__("subprocess").run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=size=64x64:rate=1",
            "-t","180","-c:v","libx264","-preset","ultrafast",self.clip],check=True)
        self.patch.start();self.addCleanup(self.patch.stop)
        self.lines,self.told=[],[]
        # a film picked on demand: the den's slot follows the player's position
        self.overrides={"big":dict(offset=10.0)}
        def stream(ch,slot,full=False,screen=None,quality=None):
            return dict(url=self.clip,title="Test Card",headers={},start=self.overrides["big"]["offset"])
        def set_sound(screen,on,volume,from_full=False): self.tv.screens[screen].update(volume=volume,sound=on)
        self.tv=types.SimpleNamespace(screens={"big":dict(volume=40,sound=True)},motion="full",overrides=self.overrides,
                                     _tls_ca=lambda:None,feedback=lambda *a:None,log=self.lines.append,
                                     channel=lambda s:(1,{"key":"c"}),slot=lambda ch:object(),stream=stream,
                                     set_sound=set_sound,_unload=lambda d:None,decks={"big":None},full_safe=False,
                                     full_failed=lambda s,why:self.told.append((s,why)))

    def start(self,how,well=False):
        with open(self.bin+"/how","w") as f: f.write(how)
        if well: open(self.bin+"/well","w").close()
        s=self.tv.stream(None,None)
        self.session=tvfull.Session(self.tv,"big",s,extra=["--vo=null","--ao=null","--fs=no","--hwdec=no"])
        self.addCleanup(lambda:(self.session.close(),self.session.thread.join(timeout=8)))

    def runs(self):
        with open(self.bin+"/runs") as f: return [json.loads(l) for l in f]

    def test_once_more_in_safe_mode_at_the_same_moment(self):
        self.start("lost",well=True)
        self.assertTrue(wait(lambda:(self.overrides["big"].get("full_position") or 0)>96,timeout=15),self.lines)
        self.assertIsNone(self.session.poll())
        first,second=self.runs()
        self.assertNotIn("--target-colorspace-hint=no",first)
        self.assertIn("--target-colorspace-hint=no",second);self.assertIn("--gpu-api=opengl",second)
        self.assertIn("--start=95.50",second)                       # where it died, not where it was opened
        self.assertIn("--volume=30",second);self.assertIn("--mute=yes",second)
        self.assertIn("--fs",first);self.assertIn("--fs",second)
        self.assertTrue(self.tv.full_safe);self.assertEqual(self.told,[])
        self.assertTrue(any(CM_ERROR in l and "safe mode" in l for l in self.lines),self.lines)

    def test_only_once_and_then_the_tv_says_why(self):
        self.start("lost")
        self.session.thread.join(15);self.assertFalse(self.session.thread.is_alive())
        self.assertEqual(len(self.runs()),2)
        self.assertEqual(self.told,[("big","the desktop closed its window")])
        self.assertEqual(self.session.poll(),0)
        self.assertEqual(self.overrides["big"],dict(offset=95.5))    # the den goes on from there
        self.assertFalse(os.path.exists(self.session.folder))

    def test_one_that_hangs_after_losing_its_window_is_ended_and_started_once_more(self):
        self.start("hang",well=True)
        first=self.session.proc
        self.assertTrue(wait(lambda:(self.overrides["big"].get("full_position") or 0)>96,timeout=15),self.lines)
        self.assertEqual(first.poll(),-9);self.assertEqual(len(self.runs()),2);self.assertIsNone(self.session.poll())

    def test_a_crash_counts_too(self):
        self.start("segv")
        self.session.thread.join(15)
        self.assertEqual(len(self.runs()),2);self.assertEqual(self.told,[("big","it crashed (SIGSEGV)")])

    def test_after_an_early_death_the_next_one_opens_in_safe_mode(self):
        self.tv.full_safe=True
        self.start("lost")
        self.session.thread.join(15)
        runs=self.runs();self.assertEqual(len(runs),1);self.assertIn("--target-colorspace-hint=no",runs[0])
        self.assertEqual(len(self.told),1)

    def test_closed_by_the_viewer_stays_closed(self):
        for how in ("back","closed"):                               # Escape or BACK; the window's own close key
            with self.subTest(how=how):
                self.start(how)
                self.session.thread.join(15)
                self.assertEqual(len(self.runs()),1);self.assertEqual(self.told,[])
                os.remove(self.bin+"/runs")

    def test_closed_by_the_den_stays_closed(self):
        self.start("lost")
        self.assertTrue(wait(lambda:os.path.exists(self.bin+"/runs")))
        self.session.close();self.session.thread.join(15)
        self.assertEqual(len(self.runs()),1);self.assertEqual(self.told,[]);self.assertFalse(self.tv.full_safe)


@unittest.skipUnless(tvfull is not None, "needs PyOpenGL")
class PictureOptions(unittest.TestCase):
    def test_nvidia_under_wayland_uses_opengl_and_keeps_hdr_and_decoding(self):
        a=tvfull.video_args(wayland=True,nvidia=True)
        self.assertIn("--gpu-api=opengl",a);self.assertIn("--gpu-context=wayland",a)
        self.assertIn("--egl-output-format=rgba16f",a);self.assertIn("--hwdec=auto",a)
        self.assertFalse([o for o in a if o.startswith("--target-colorspace-hint")])

    def test_everything_else_keeps_mpvs_own_choice(self):
        for wayland,nvidia in ((True,False),(False,True),(False,False)):
            self.assertEqual(tvfull.video_args(wayland=wayland,nvidia=nvidia),["--hwdec=auto","--hwdec-codecs=all"])

    def test_safe_mode_on_x11_names_no_wayland_context(self):
        a=tvfull.video_args(safe=True,wayland=False,nvidia=True)
        self.assertIn("--target-colorspace-hint=no",a)
        self.assertFalse([o for o in a if o.startswith("--gpu-context")])


if __name__=="__main__":unittest.main()
