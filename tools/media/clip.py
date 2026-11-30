#!/usr/bin/env python3
"""Short loops and tours from the products' own headless renders, encoded for the page they go on.

    tools/media/clip.py STORYBOARD.json OUTDIR [--frames DIR]

A storyboard lists shots; each is a still (a render) held for a while with a slow push in, or
a folder of frames (a renderer's own frame dump) played at its rate. Shots meet with a
crossfade. Everything is drawn by ffmpeg from files: no screen, no window, no sound.

    {
      "id": "desktop-tour",
      "size": [1600, 900],            the master's size; stills are fitted and centred on "bg"
      "fps": 30,
      "bg": "#060b07",
      "fade": 0.6,                    crossfade between shots, seconds
      "shots": [
        {"still": "docs/images/hero-wick.webp", "seconds": 3, "zoom": 1.06, "focus": [0.5, 0.5]},
        {"frames": "out/loop/%04d.png", "fps": 15, "seconds": 4}
      ],
      "outputs": ["webp", "mp4"],     any of webp (animated, 960 wide), mp4 (H.264, muted, faststart),
                                      gif (800 wide, 12 fps), poster (the first frame, WebP)
      "budget_kb": 2000               the README's limit: webp is re-encoded smaller until it fits
    }

Paths are relative to the current folder. Writes OUTDIR/ID.{webp,mp4,gif} and ID-poster.webp and
prints each file's size. Which format for which page: animated WebP where Markdown shows it (GitHub
READMEs, PR bodies), MP4 with a poster where a page can use <video muted loop playsinline> (the
manual, the websites), GIF only where neither works.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def ff(*args):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"clip: ffmpeg failed: {r.stderr[-1500:]}")


def shot_clip(shot, size, fps, bg, tmp: Path, n: int) -> Path:
    w, h = size
    out = tmp / f"shot-{n:02d}.mp4"
    secs = float(shot.get("seconds", 3))
    if "still" in shot:
        zoom = float(shot.get("zoom", 1.0))
        fx, fy = shot.get("focus", [0.5, 0.5])
        frames = max(1, round(secs * fps))
        # fit the still inside the frame on bg, then push in towards focus over the shot
        fit = (f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,"
               f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color={bg},setsar=1")
        if zoom > 1.0:
            # zoompan on a 2x upscale keeps the push smooth (no 1-pixel stepping)
            push = (f",scale={w * 2}:{h * 2}:flags=lanczos,zoompan=z='1+({zoom}-1)*on/{frames}':"
                    f"x='({fx})*(iw-iw/zoom)':y='({fy})*(ih-ih/zoom)':d={frames}:s={w}x{h}:fps={fps}")
        else:
            push = f",fps={fps}"
        ff("-loop", "1", "-t", f"{secs}", "-i", shot["still"], "-vf", fit + push + ",format=yuv420p",
           "-frames:v", str(frames), "-c:v", "libx264", "-crf", "16", "-preset", "medium", str(out))
    else:
        rate = shot.get("fps", fps)
        ff("-framerate", str(rate), "-i", shot["frames"], "-t", f"{secs}", "-vf",
           f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color={bg},"
           f"fps={fps},format=yuv420p", "-c:v", "libx264", "-crf", "16", "-preset", "medium", str(out))
    return out


def duration(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    return float(r.stdout.strip())


def master(board, tmp: Path) -> Path:
    size, fps, bg, fade = board.get("size", [1600, 900]), board.get("fps", 30), board.get("bg", "#060b07"), board.get("fade", 0.6)
    clips = [shot_clip(s, size, fps, bg, tmp, i) for i, s in enumerate(board["shots"])]
    out = tmp / "master.mp4"
    if len(clips) == 1:
        clips[0].replace(out)
        return out
    inputs, graph, last, offset = [], [], "[0:v]", 0.0
    for c in clips:
        inputs += ["-i", str(c)]
    for i in range(1, len(clips)):
        offset += duration(clips[i - 1]) - fade
        tag = f"[x{i}]"
        graph.append(f"{last}[{i}:v]xfade=transition=fade:duration={fade}:offset={offset:.3f}{tag}")
        last = tag
    if board.get("loop", True):
        # fade the end back into the first frame so the loop has no seam
        graph.append(f"{last}fade=t=out:st={offset + duration(clips[-1]) - fade:.3f}:d={fade}:color={bg}[v]")
        last = "[v]"
    ff(*inputs, "-filter_complex", ";".join(graph), "-map", last, "-c:v", "libx264", "-crf", "16", "-preset", "medium",
       "-pix_fmt", "yuv420p", str(out))
    return out


def encode(board, m: Path, outdir: Path):
    outdir.mkdir(parents=True, exist_ok=True)
    i = board["id"]
    made = []
    outs = board.get("outputs", ["webp", "mp4", "poster"])
    if "mp4" in outs:
        p = outdir / f"{i}.mp4"
        ff("-i", str(m), "-an", "-c:v", "libx264", "-profile:v", "high", "-crf", str(board.get("crf", 26)), "-preset", "slow",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(p))
        made.append(p)
    if "webp" in outs:
        p = outdir / f"{i}.webp"
        width, q, fps = board.get("webp_width", 960), 72, board.get("webp_fps", 15)
        budget = board.get("budget_kb", 2000) * 1024
        while True:
            ff("-i", str(m), "-vf", f"fps={fps},scale={width}:-2:flags=lanczos", "-c:v", "libwebp_anim" if False else "libwebp",
               "-quality", str(q), "-compression_level", "6", "-loop", "0", "-preset", "picture", "-an", str(p))
            if p.stat().st_size <= budget or q <= 40:
                break
            q -= 8
            if q <= 48 and width > 720:
                width, q = width - 160, 64
        made.append(p)
    if "gif" in outs:
        p = outdir / f"{i}.gif"
        ff("-i", str(m), "-filter_complex",
           "fps=12,scale=800:-2:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=sierra2_4a",
           "-loop", "0", str(p))
        made.append(p)
    if "poster" in outs:
        p = outdir / f"{i}-poster.webp"
        ff("-i", str(m), "-frames:v", "1", "-q:v", "82", str(p))
        made.append(p)
    for p in made:
        print(f"clip: {p} {p.stat().st_size // 1024} KB")
    return made


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    board = json.loads(Path(argv[0]).read_text())
    with tempfile.TemporaryDirectory(prefix="clip.") as t:
        m = master(board, Path(t))
        encode(board, m, Path(argv[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
