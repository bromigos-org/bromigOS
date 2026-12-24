#!/usr/bin/env python3
"""A world's ambient sounds, synthesised in code (no model): noise, filters and envelopes,
rendered to WAV and checked, never played (docs/worlds.md, "Sounds").

  synth.py SOUND OUT.wav [--seconds S] [--seed N]
  synth.py check WAV...        peak and loudness of each, and whether a loop's seam is clean

SOUND is one of: wind (gusting wind over ice), motor (a dish's slew motor), radio (a radio's
hiss and squelch), grind (tracked feet on ice, far off), crack (ice settling); and for Sunder:
sandwind (wind over sand, its grains hissing), cloth (an awning's sailcloth snapping), tick
(hull metal ticking as it cools), creak (a crane cable creaking under load); and for Cinder:
furnace (a furnace's roar), hammer (drop hammers on iron, far off), chain (a crane's chain
and cable running), crow (a cinder-crow's rasping call).
The lab has no sound-effects model yet; these stand until it does.
"""
import argparse
import sys
import wave

import numpy as np

RATE = 22050                     # mono, as the other worlds' sounds


def lp_fast(x, cutoff):
    """A low-pass by FFT (a smooth roll-off): fast enough for long noise."""
    f = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(len(x), 1 / RATE)
    f *= 1.0 / np.sqrt(1.0 + (freqs / cutoff) ** 4)
    return np.fft.irfft(f, len(x))


def hp_fast(x, cutoff):
    f = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(len(x), 1 / RATE)
    f *= 1.0 - 1.0 / np.sqrt(1.0 + (freqs / cutoff) ** 4)
    return np.fft.irfft(f, len(x))


def loop_fade(x, seconds=0.6):
    """Make a clip loop: its tail crossfaded into its head."""
    n = int(seconds * RATE)
    head, tail = x[:n].copy(), x[-n:].copy()
    w = np.linspace(0, 1, n)
    x = x[:-n].copy()
    x[:n] = head * w + tail * (1 - w)
    return x


def env(n, attack, release):
    e = np.ones(n)
    a, r = int(attack * RATE), int(release * RATE)
    if a:
        e[:a] = np.linspace(0, 1, a)
    if r:
        e[-r:] *= np.linspace(1, 0, r)
    return e


def wind(seconds, rng):
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    base = lp_fast(rng.standard_normal(n), 520)
    whistle = hp_fast(lp_fast(rng.standard_normal(n), 1800), 900) * 0.35
    gust = 0.55 + 0.45 * np.sin(2 * np.pi * t / seconds * 2 + 1.0) * np.sin(2 * np.pi * t / seconds * 3 + 0.3)
    x = (base + whistle * gust) * gust
    return loop_fade(x)


def motor(seconds, rng):
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    ramp = np.clip(np.minimum(t / 0.6, (seconds - t) / 0.8), 0, 1)
    f = 95 + 40 * ramp
    phase = 2 * np.pi * np.cumsum(f) / RATE
    tone = sum(np.sin(phase * k) / k for k in (1, 2, 3, 5)) * 0.4
    gear = (np.sin(phase * 7) > 0.97) * 0.25 * ramp
    hum = lp_fast(rng.standard_normal(n), 300) * 0.15
    return lp_fast((tone * ramp + gear + hum) * env(n, 0.05, 0.3), 2200)   # a motor in a housing: no fizz


def radio(seconds, rng):
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    hiss = hp_fast(rng.standard_normal(n), 2500) * 0.35
    flutter = 0.7 + 0.3 * np.sin(2 * np.pi * 3.3 * t) * np.sin(2 * np.pi * 0.7 * t)
    x = hiss * flutter
    for at in (0.35, seconds * 0.62):                       # squelch tails
        i = int(at * RATE)
        k = int(0.12 * RATE)
        x[i:i + k] += hp_fast(rng.standard_normal(k), 900) * np.linspace(1, 0, k) * 0.9
    carrier = np.sin(2 * np.pi * 1020 * t) * 0.04 * (np.sin(2 * np.pi * 0.25 * t) > 0.6)
    return loop_fade(x + carrier, 0.4)


def grind(seconds, rng):
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    rumble = lp_fast(rng.standard_normal(n), 140) * 1.4
    x = rumble.copy()
    step = 0.46
    for k in range(int(seconds / step)):                    # each track plate meeting the ice
        i = int((k * step + rng.uniform(0, 0.05)) * RATE)
        m = int(0.09 * RATE)
        if i + m < n:
            clank = lp_fast(rng.standard_normal(m), 900) * np.exp(-np.linspace(0, 6, m))
            x[i:i + m] += clank * 1.6
    far = lp_fast(x, 1100)                                  # it's far off: the highs are gone
    return far * env(n, 0.4, 0.6)


def crack(seconds, rng):
    n = int(seconds * RATE)
    x = np.zeros(n)
    i0 = int(0.05 * RATE)
    m = int(0.02 * RATE)
    x[i0:i0 + m] = rng.standard_normal(m) * np.exp(-np.linspace(0, 4, m)) * 2.2   # the snap
    t = np.arange(n - i0) / RATE
    ring = sum(np.sin(2 * np.pi * f * t + rng.uniform(0, 6)) * np.exp(-t * d)     # the ice singing after
               for f, d in ((310, 2.2), (530, 3.0), (890, 4.5), (1430, 6.0))) * 0.25
    x[i0:] += ring
    x += lp_fast(rng.standard_normal(n), 200) * 0.05 * np.exp(-np.arange(n) / RATE * 2)
    return x


def sandwind(seconds, rng):
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    base = lp_fast(rng.standard_normal(n), 380)
    gust = 0.5 + 0.5 * np.sin(2 * np.pi * t / seconds * 2 + 0.4) * np.sin(2 * np.pi * t / seconds * 3 + 1.1)
    grains = hp_fast(rng.standard_normal(n), 3000) * 0.5 * gust ** 2          # the hiss rides the gusts
    return loop_fade((base + grains) * (0.4 + 0.6 * gust))


def cloth(seconds, rng):
    n = int(seconds * RATE)
    x = np.zeros(n)
    for at in (0.1, 0.42, 0.58):                            # a gust, then two snaps
        i, m = int(at * RATE), int(0.07 * RATE)
        if i + m < n:
            x[i:i + m] += lp_fast(rng.standard_normal(m), 2400) * np.exp(-np.linspace(0, 7, m)) * 1.6
    x += lp_fast(rng.standard_normal(n), 600) * 0.12 * env(n, 0.05, 0.3)
    return x


def tick(seconds, rng):
    n = int(seconds * RATE)
    x = np.zeros(n)
    at = 0.05
    while at < seconds - 0.2:                               # metal cooling: uneven ticks
        i, m = int(at * RATE), int(0.03 * RATE)
        t = np.arange(m) / RATE
        f = rng.uniform(1800, 3200)
        x[i:i + m] += np.sin(2 * np.pi * f * t) * np.exp(-t * 160) * rng.uniform(0.5, 1.0)
        at += rng.uniform(0.25, 0.9)
    return x


def creak(seconds, rng):
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    f = 140 + 60 * np.sin(2 * np.pi * t / seconds * 0.9) + 12 * rng.standard_normal(n).cumsum() / np.sqrt(n)
    phase = 2 * np.pi * np.cumsum(f) / RATE
    stick = (np.sin(phase) > 0.3).astype(float)              # stick-slip: a rough, rasping tone
    tone = lp_fast(stick - stick.mean(), 1600)
    return tone * env(n, 0.2, 0.5) * (0.6 + 0.4 * np.sin(2 * np.pi * t * 1.3))


def furnace(seconds, rng):
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    roar = lp_fast(rng.standard_normal(n), 220)                  # the fire's low roar
    draught = 0.6 + 0.4 * np.sin(2 * np.pi * t / seconds * 3 + 0.7) * np.sin(2 * np.pi * t / seconds * 2)
    crackle = np.zeros(n)
    for _ in range(int(seconds * 6)):                           # sparks snapping in it
        i, m = rng.integers(0, n - 200), 120
        crackle[i:i + m] += rng.standard_normal(m) * np.exp(-np.linspace(0, 9, m)) * rng.uniform(0.2, 0.6)
    return loop_fade(roar * draught + hp_fast(crackle, 1500) * 0.4)


def hammer(seconds, rng):
    n = int(seconds * RATE)
    x = np.zeros(n)
    at = 0.08
    while at < seconds - 0.5:                                   # a drop hammer: a thud and a ring
        i, m = int(at * RATE), int(0.45 * RATE)
        t = np.arange(m) / RATE
        f = rng.uniform(320, 420)
        ring = sum(np.sin(2 * np.pi * f * k * t) / k for k in (1.0, 2.76, 5.4)) * np.exp(-t * 9)
        thud = lp_fast(rng.standard_normal(m), 160) * np.exp(-t * 30) * 3.0
        x[i:i + m] += (ring + thud) * rng.uniform(0.7, 1.0)
        at += rng.uniform(0.7, 1.1)
    return lp_fast(x, 2600)                                     # far off: the top rolled away


def chain(seconds, rng):
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    x = lp_fast(rng.standard_normal(n), 900) * 0.15 * env(n, 0.3, 0.6)   # the cable hissing on its drum
    rate = 9.0
    at = 0.15
    while at < seconds - 0.4:                                   # links clinking over a sheave
        i, m = int(at * RATE), int(0.06 * RATE)
        tt = np.arange(m) / RATE
        f = rng.uniform(2100, 3400)
        x[i:i + m] += np.sin(2 * np.pi * f * tt) * np.exp(-tt * 70) * rng.uniform(0.3, 0.8)
        at += 1.0 / rate * rng.uniform(0.7, 1.3)
    return x * (0.7 + 0.3 * np.sin(2 * np.pi * t / seconds))


def crow(seconds, rng):
    n = int(seconds * RATE)
    x = np.zeros(n)
    for at in (0.05, 0.55):                                     # two rasping caws
        m = int(0.32 * RATE)
        i = int(at * RATE)
        if i + m > n:
            break
        t = np.arange(m) / RATE
        f = 520 - 140 * t / t[-1] + 20 * np.sin(2 * np.pi * 37 * t)
        phase = 2 * np.pi * np.cumsum(f) / RATE
        buzz = np.sign(np.sin(phase)) * (1 + 0.6 * rng.standard_normal(m))   # a harsh, noisy voice
        caw = lp_fast(hp_fast(buzz, 500), 3200) * env(m, 0.02, 0.12)
        x[i:i + m] += caw * rng.uniform(0.8, 1.0)
    return x


SOUNDS = {"wind": (wind, 12.0), "motor": (motor, 3.2), "radio": (radio, 6.0), "grind": (grind, 4.0),
          "crack": (crack, 2.4), "sandwind": (sandwind, 12.0), "cloth": (cloth, 1.2), "tick": (tick, 4.0),
          "creak": (creak, 2.6), "furnace": (furnace, 6.0), "hammer": (hammer, 4.0), "chain": (chain, 3.0),
          "crow": (crow, 1.0)}
# the furnace is 6 s, not 12 like the other worlds' winds: 12 s of it is 491 KiB, over the
# 256 KiB a binary file committed to this repository may be


def write(x, out, peak_db=-6.0):
    x = x / max(1e-9, np.abs(x).max()) * (10 ** (peak_db / 20))
    pcm = np.clip(x * 32767, -32768, 32767).astype(np.int16)
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())


def read(path):
    with wave.open(path, "rb") as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64) / 32768
        return x, w.getframerate()


def check(paths):
    bad = 0
    for p in paths:
        x, rate = read(p)
        peak = 20 * np.log10(max(np.abs(x).max(), 1e-9))
        rms = 20 * np.log10(max(np.sqrt(np.mean(x ** 2)), 1e-9))
        seam = abs(x[0] - x[-1])
        clip = int((np.abs(x) > 0.999).sum())
        ok = peak <= -0.5 and clip == 0 and -40 < rms < -8
        bad += not ok
        print(f"{p}: {len(x) / rate:.1f} s, peak {peak:.1f} dBFS, loudness {rms:.1f} dBFS, "
              f"seam {seam:.3f}, clipped {clip}: {'ok' if ok else 'FAIL'}")
    return 1 if bad else 0


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "check":
        sys.exit(check(sys.argv[2:]))
    ap = argparse.ArgumentParser()
    ap.add_argument("sound", choices=sorted(SOUNDS))
    ap.add_argument("out")
    ap.add_argument("--seconds", type=float)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--peak", type=float, default=-6.0)
    a = ap.parse_args()
    fn, default = SOUNDS[a.sound]
    write(fn(a.seconds or default, np.random.default_rng(a.seed)), a.out, a.peak)


if __name__ == "__main__":
    main()
