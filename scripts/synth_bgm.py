#!/usr/bin/env python3
"""Original F1-style background music + engine SFX synthesizer (pure numpy, no samples).

Everything is generated from oscillators and filtered noise, so the track is
100% original and safe to publish (no stock/licensed music, no voice-over).

Sound design (150 BPM, D minor, default 16.0 s, 48 kHz stereo 16-bit WAV):
  * 0 .. groove start : three F1 V6-hybrid style revs (fire-up, lift, big rev)
  * groove            : four-on-the-floor kick, clap on 2 & 4, 16th hats,
                        saw+square sub bass with sidechain ducking, supersaw
                        pad chords, saw lead with dotted-eighth echoes
  * scene cuts        : crash + riser + down-shift engine chirp at every
                        scene boundary (duration / scenes)
  * ending            : long engine rev + sub boom, short fade-out

Usage:
  python synth_bgm.py --out .work/vid/hf/assets/audio/bgm.wav
  python synth_bgm.py --out bgm_15s.wav --duration 15 --bpm 150 --seed 1
"""
import argparse
import os
import wave

import numpy as np

SR = 48000


def synthesize(dur=16.0, bpm=150.0, seed=20261228, scenes=5):
    N = int(SR * dur)
    rng = np.random.default_rng(seed)
    mix = np.zeros((N, 2))

    # ------------------------------------------------------------------ helpers
    def midi(n):
        return 440.0 * 2 ** ((n - 69) / 12.0)

    def add(buf, sig, start, gain=1.0, pan=0.0):
        """Add mono sig into stereo buf at start seconds. pan -1..1."""
        i0 = int(round(start * SR))
        if i0 >= N or i0 < 0:
            return
        n = min(len(sig), N - i0)
        if n <= 0:
            return
        s = sig[:n] * gain
        l = np.cos((pan + 1) * np.pi / 4)
        r = np.sin((pan + 1) * np.pi / 4)
        buf[i0:i0 + n, 0] += s * l
        buf[i0:i0 + n, 1] += s * r

    def fftfilt(sig, kind, fc, q=1.0):
        n = len(sig)
        f = np.fft.rfftfreq(n, 1 / SR)
        f[0] = 1e-6
        if kind == "hp":
            H = (f / fc) ** 2 / np.sqrt(1 + (f / fc) ** 4)
        elif kind == "lp":
            H = 1.0 / np.sqrt(1 + (f / fc) ** 4)
        else:  # gaussian band-pass around fc; q controls width
            bw = fc / q
            H = np.exp(-0.5 * ((f - fc) / (bw / 2)) ** 2)
        return np.fft.irfft(np.fft.rfft(sig) * H, n)

    def saw_add(freq, dur_s, K=14, detune=0.0, phase=0.0):
        n = int(dur_s * SR)
        t = np.arange(n) / SR
        f = freq * (2 ** (detune / 1200.0))
        K = max(1, min(K, int(SR * 0.45 / max(f, 1))))
        out = np.zeros(n)
        for k in range(1, K + 1):
            out += np.sin(2 * np.pi * k * f * t + k * phase) / k
        return out * (2 / np.pi)

    def square_add(freq, dur_s, K=12, detune=0.0, phase=0.0):
        n = int(dur_s * SR)
        t = np.arange(n) / SR
        f = freq * (2 ** (detune / 1200.0))
        K = max(1, min(K, int(SR * 0.45 / max(f, 1))))
        out = np.zeros(n)
        for k in range(1, K + 1, 2):
            out += np.sin(2 * np.pi * k * f * t + k * phase) / k
        return out * (4 / np.pi)

    # ------------------------------------------------------------------ timing
    BEAT = 60.0 / bpm
    BAR = 4 * BEAT
    GROOVE_START = BAR                      # one bar of engine intro (1.6 s @150)
    SCENE_LEN = dur / scenes
    BOUNDS = [round(i * SCENE_LEN, 3) for i in range(scenes + 1)]
    N_BEATS = int(round((dur - GROOVE_START) / BEAT))
    N_BARS = int(round((dur - GROOVE_START) / BAR))

    # ------------------------------------------------------------------ drums
    def kick(amp=1.0):
        d = 0.42
        n = int(d * SR)
        t = np.arange(n) / SR
        f = 44 + 126 * np.exp(-t / 0.035)   # pitch sweep 170 -> 44 Hz
        ph = 2 * np.pi * np.cumsum(f) / SR
        body = np.sin(ph) * np.exp(-t / 0.16)
        click = rng.normal(0, 1, n) * np.exp(-t / 0.003) * 0.18
        click = fftfilt(click, "hp", 1800)
        return (body + click) * amp

    def clap_snare(amp=1.0):
        d = 0.30
        n = int(d * SR)
        t = np.arange(n) / SR
        noise = fftfilt(rng.normal(0, 1, n), "bp", 1800, q=1.2)
        env = np.zeros(n)
        for off in (0.0, 0.011, 0.023):
            i = int(off * SR)
            env[i:] += np.exp(-(t[: n - i]) / 0.055) * 0.7
        env += np.exp(-t / 0.16) * 0.35
        body = np.sin(2 * np.pi * 190 * t) * np.exp(-t / 0.06) * 0.35
        return (noise * env * 0.75 + body) * amp

    def hat(amp=1.0, decay=0.022):
        n = int(max(0.12, decay * 5) * SR)
        t = np.arange(n) / SR
        noise = fftfilt(rng.normal(0, 1, n), "hp", 8200)
        return noise * np.exp(-t / decay) * amp

    def crash(amp=1.0, decay=0.55):
        n = int(1.6 * SR)
        t = np.arange(n) / SR
        noise = fftfilt(rng.normal(0, 1, n), "hp", 5200)
        shimmer = fftfilt(rng.normal(0, 1, n), "bp", 9000, q=2.0)
        return (noise * 0.8 + shimmer * 0.4) * np.exp(-t / decay) * amp

    K = kick(1.0)
    add(mix, K, 0.0, gain=0.55)             # opening impact
    for b in range(N_BEATS):
        add(mix, K, GROOVE_START + b * BEAT, gain=0.62)

    CL = clap_snare(1.0)
    for b in range(N_BEATS):
        if b % 4 in (1, 3):
            add(mix, CL, GROOVE_START + b * BEAT, gain=0.42, pan=0.0)

    for i in range(int((dur - GROOVE_START) / (BEAT / 4))):
        t = GROOVE_START + i * BEAT / 4
        if i % 4 == 2:                      # open hat offbeat
            add(mix, hat(1.0, decay=0.085), t, gain=0.052, pan=0.28 if (i // 4) % 2 else -0.28)
        else:
            acc = 0.95 if i % 4 == 0 else (0.62 if i % 2 == 0 else 0.42)
            add(mix, hat(acc, decay=0.018), t, gain=0.045, pan=-0.18 if i % 2 else 0.18)

    # crashes: groove start, every bar line (alternating weight), final hit
    crash_list = [(GROOVE_START, 0.20)]
    for k in range(1, N_BARS + 1):
        t = GROOVE_START + k * BAR
        if t >= dur - 0.05:
            break
        crash_list.append((t, 0.12 if k % 2 == 1 else 0.075))
    crash_list.append((dur - 0.4, 0.17))
    for t, g in crash_list:
        add(mix, crash(1.0), t, gain=g)

    # ------------------------------------------------------------------ bass
    def bass_note(freq, dur_s=0.11, amp=1.0, bright=1.0):
        n = int(dur_s * SR)
        t = np.arange(n) / SR
        s = saw_add(freq, dur_s, K=int(9 * bright)) * 0.65 + square_add(freq, dur_s, K=int(7 * bright)) * 0.28
        sub = np.sin(2 * np.pi * freq * t) * 0.55
        env = np.minimum(t / 0.004, 1.0) * np.exp(-t / (dur_s * 0.55))
        return (s + sub) * env * amp

    roots = [38, 38, 34, 34, 41, 41, 36, 36, 38, 38]   # D2 D2 Bb1 Bb1 F2 F2 C2 C2 D2 D2
    pat = [0, 0, 12, 0, 0, 12, 0, 0, 0, 12, 0, 0, 7, 0, 12, 0]
    acc = [1.0, 0.62, 0.86, 0.66, 0.92, 0.86, 0.62, 0.72, 1.0, 0.86, 0.64, 0.72, 0.9, 0.62, 0.86, 0.7]
    for bar in range(N_BARS):
        t_bar = GROOVE_START + bar * BAR
        root = roots[bar % len(roots)]
        for s in range(16):
            t = t_bar + s * BEAT / 4
            if t >= dur - 0.05:
                continue
            add(mix, bass_note(midi(root + pat[s]), dur_s=BEAT / 4 * 0.92, amp=acc[s]), t, gain=0.30)

    # sidechain ducking curve keyed to kicks
    dt = np.arange(N) / SR
    duck = np.ones(N)
    for kt in [GROOVE_START + b * BEAT for b in range(N_BEATS)] + [0.0]:
        rel = dt - kt
        m = (rel >= 0) & (rel < 0.4)
        duck[m] = np.minimum(duck[m], 1 - 0.55 * np.exp(-rel[m] / 0.10))
    mix *= duck[:, None]

    # ------------------------------------------------------------------ pad chords (supersaw, wide)
    CHORDS = {
        "Dm": [62, 65, 69, 74],
        "Bb": [58, 62, 65, 70],
        "F": [60, 65, 69, 72],
        "C": [60, 64, 67, 72],
    }
    prog = ["Dm", "Dm", "Bb", "Bb", "F", "F", "C", "C", "Dm", "Dm"]
    for bar in range(N_BARS):
        name = prog[bar % len(prog)]
        t_bar = GROOVE_START + bar * BAR
        pdur = BAR + 0.12
        n = int(pdur * SR)
        t = np.arange(n) / SR
        env = np.minimum(t / 0.09, 1.0) * np.where(t > BAR - 0.05, np.exp(-(t - (BAR - 0.05)) / 0.08), 1.0)
        for note in CHORDS[name]:
            f = midi(note)
            for det, pan in [(-9, -0.65), (0, 0.0), (9, 0.65), (0.6, -0.3)]:
                sig = saw_add(f, pdur, K=9, detune=det, phase=rng.uniform(0, 6)) * env
                add(mix, sig, t_bar, gain=0.038, pan=pan)

    # ------------------------------------------------------------------ lead melody
    EIGHTH = BEAT / 2
    MEL = {
        "Dm": [(0, 74, 1, 1.0), (1, 77, 1, 0.9), (2, 81, 1, 0.95), (3, 79, 0.5, 0.7), (3.5, 77, 1.5, 0.85), (5, 74, 1, 0.8), (6, 76, 1, 0.75), (7, 77, 1, 0.8)],
        "Bb": [(0, 70, 1, 0.9), (1, 74, 1, 0.9), (2, 77, 1, 0.95), (3, 77, 0.5, 0.75), (3.5, 79, 1, 0.85), (4.5, 77, 1, 0.85), (5.5, 74, 1.5, 0.9), (7, 72, 1, 0.7)],
        "F":  [(0, 77, 1, 0.95), (1, 81, 1, 0.95), (2, 84, 1, 1.0), (3, 81, 0.5, 0.8), (3.5, 79, 1, 0.85), (4.5, 81, 1, 0.9), (5.5, 77, 1.5, 0.9), (7, 79, 1, 0.75)],
        "C":  [(0, 76, 1, 0.9), (1, 79, 1, 0.9), (2, 84, 1, 1.0), (3, 79, 0.5, 0.8), (3.5, 76, 1, 0.85), (4.5, 74, 1, 0.8), (5.5, 72, 1, 0.75), (6.5, 74, 1.5, 0.85)],
    }

    def lead_note(f, dur_s, amp=1.0):
        n = int(dur_s * SR)
        t = np.arange(n) / SR
        s = saw_add(f, dur_s, K=12) * 0.55 + square_add(f * 1.002, dur_s, K=9) * 0.28
        s += saw_add(f, dur_s, K=10, detune=11) * 0.25
        env = np.minimum(t / 0.012, 1.0) * np.exp(-t / (dur_s * 0.75))
        return s * env * amp

    for bar in range(N_BARS):
        name = prog[bar % len(prog)]
        t_bar = GROOVE_START + bar * BAR
        for (pos8, note, dur8, amp) in MEL[name]:
            t = t_bar + pos8 * EIGHTH
            nd = min(dur8 * EIGHTH * 0.92, dur - t - 0.02)
            if nd <= 0.03:
                continue
            add(mix, lead_note(midi(note), nd, amp), t, gain=0.155, pan=0.05)
            for dly, g, pg in [(0.30, 0.075, -0.35), (0.60, 0.045, 0.4)]:   # dotted-eighth echoes
                ed = max(0.05, nd * 0.7)
                e = lead_note(midi(note), ed, amp) * np.exp(-np.arange(int(ed * SR)) / SR / 0.12)
                add(mix, e, t + dly, gain=g * 0.9, pan=pg)

    # ------------------------------------------------------------------ risers / whooshes
    def riser(dur_s=0.8, f0=220, f1=1800, amp=1.0):
        n = int(dur_s * SR)
        t = np.arange(n) / SR
        f = f0 * (f1 / f0) ** (t / dur_s)
        ph = 2 * np.pi * np.cumsum(f) / SR
        tone = np.sin(ph) * 0.25 + np.sin(2 * ph) * 0.1
        noise = fftfilt(rng.normal(0, 1, n), "hp", 1200)
        env = (t / dur_s) ** 2.2
        return (tone + noise * 0.22) * env * amp

    riser_ends = [(GROOVE_START, 0.24)] + [(b, 0.10) for b in BOUNDS[1:-1]]
    for t_end, g in riser_ends:
        add(mix, riser(min(0.8, GROOVE_START), 180, 1500), t_end - min(0.8, GROOVE_START), gain=g, pan=0.0)

    # ------------------------------------------------------------------ F1 V6 hybrid engine revs
    def engine_rev(rev_dur, f_start=95.0, f_end=240.0, env_peak=0.55, amp=1.0):
        n = int(rev_dur * SR)
        t = np.arange(n) / SR
        x = t / rev_dur
        f = f_start + (f_end - f_start) * (1 - np.exp(-5.5 * x)) / (1 - np.exp(-5.5))
        f = f * (1 + 0.012 * np.sin(2 * np.pi * 17 * t))
        ph = 2 * np.pi * np.cumsum(f) / SR
        out = np.zeros(n)
        # firing-order harmonics + half-order growl
        for mult, a in [(1.0, 1.0), (1.5, 0.45), (2.0, 0.7), (2.5, 0.3), (3.0, 0.42), (4.0, 0.25), (6.0, 0.15)]:
            out += a * np.sin(mult * ph + rng.uniform(0, 6))
        out += 0.16 * np.sign(np.sin(ph * 2 + 0.4))       # rasp
        whine_f = 900 + 2400 * (1 - np.exp(-6 * x))      # turbo / MGU-K whine
        wh = np.sin(2 * np.pi * np.cumsum(whine_f) / SR) * 0.10
        wh += np.sin(2 * np.pi * np.cumsum(whine_f * 1.5) / SR) * 0.05
        nz = fftfilt(rng.normal(0, 1, n), "bp", 600, q=0.8) * 0.10   # intake
        env = np.minimum(t / 0.03, 1.0) * (0.55 + 0.45 * np.exp(-((x - env_peak) / 0.42) ** 2))
        env = env * np.minimum((rev_dur - t) / 0.05, 1.0)
        return (out * 0.42 + wh + nz) * env * amp

    # opening rev sequence: rev, lift, big rev (ends right at the groove drop)
    g0 = GROOVE_START
    add(mix, engine_rev(0.42, 80, 190, 0.7), 0.00, gain=0.40, pan=-0.1)
    add(mix, engine_rev(0.36, 210, 120, 0.2), 0.25 * g0, gain=0.34, pan=0.1)
    add(mix, engine_rev(0.84, 90, 255, 0.78), 0.46 * g0, gain=0.46, pan=-0.05)
    # down-shift chirps on scene changes, big rev into the ending
    for i, b in enumerate(BOUNDS[1:-1]):
        t = b - 0.08
        g = [0.20, 0.17, 0.17, 0.19][min(i, 3)]
        add(mix, engine_rev(0.32, 230, 110, 0.15), t, gain=g, pan=0.12)
        add(mix, engine_rev(0.52, 90, 235, 0.6), t + 0.26, gain=g * 0.9, pan=-0.12)
    add(mix, engine_rev(0.32, 230, 110, 0.15), dur - 0.45, gain=0.24, pan=0.12)
    add(mix, engine_rev(0.52, 90, 235, 0.6), dur - 0.19, gain=0.216, pan=-0.12)
    add(mix, engine_rev(1.0, 100, 265, 0.62), dur - 1.05, gain=0.32, pan=0.0)

    # ------------------------------------------------------------------ sub impacts
    def sub_boom(dur_s=0.9, f=55.0, amp=1.0):
        n = int(dur_s * SR)
        t = np.arange(n) / SR
        return (np.sin(2 * np.pi * f * t) * np.exp(-t / 0.25)
                + fftfilt(rng.normal(0, 1, n), "lp", 120) * np.exp(-t / 0.1) * 0.5) * amp

    add(mix, sub_boom(1.0, 50), 0.0, gain=0.55, pan=0.0)
    add(mix, sub_boom(0.7, 52), GROOVE_START, gain=0.40, pan=0.0)
    add(mix, sub_boom(0.8, 50), dur - 0.4, gain=0.42, pan=0.0)

    # ------------------------------------------------------------------ master
    mix = np.tanh(mix * 1.32) / 1.05          # bus saturation + ~1 dB of drive so LUFS lands near -13
    peak = float(np.max(np.abs(mix))) or 1.0
    mix = mix / peak * 0.89                   # about -1 dBFS sample peak
    fo = int(0.18 * SR)                       # fade-out last 180 ms
    mix[-fo:] *= np.linspace(1, 0, fo)[:, None] ** 1.5
    fi = int(0.006 * SR)                      # 6 ms fade-in (click-free)
    mix[:fi] *= np.linspace(0, 1, fi)[:, None]
    return mix


def write_wav(mix, out_path):
    out_path = os.path.abspath(out_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    pcm = np.clip(mix * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(out_path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return out_path


def main():
    ap = argparse.ArgumentParser(description="Synthesize original F1-style BGM (no samples, no voice).")
    ap.add_argument("--out", required=True, help="output WAV path (48 kHz stereo 16-bit)")
    ap.add_argument("--duration", type=float, default=16.0, help="total seconds (default 16.0, keep <= 20 for XHS)")
    ap.add_argument("--bpm", type=float, default=150.0, help="tempo (default 150)")
    ap.add_argument("--scenes", type=int, default=5, help="number of video scenes; engine chirps/crashes land on scene cuts")
    ap.add_argument("--seed", type=int, default=20261228, help="noise seed (change for a different variation)")
    a = ap.parse_args()
    if a.duration < a.bpm and a.duration < 4:
        raise SystemExit("duration too short")
    if a.scenes < 2:
        raise SystemExit("scenes must be >= 2")
    mix = synthesize(dur=a.duration, bpm=a.bpm, seed=a.seed, scenes=a.scenes)
    path = write_wav(mix, a.out)
    print("wrote %s  dur=%.2fs  peak=%.3f  rms=%.3f" % (path, len(mix) / SR, float(np.max(np.abs(mix))), float(np.sqrt(np.mean(mix ** 2)))))


if __name__ == "__main__":
    main()
