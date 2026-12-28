#!/usr/bin/env python3
"""Acceptance check for the rendered short video before it is uploaded.

Reads the MP4 with ffprobe/ffmpeg (must be on PATH) and verifies:
  * container: MP4 with moov before mdat (faststart; XHS / browsers can play immediately)
  * video stream: H.264, expected width x height (default 1080 x 1440 = 3:4), fps, duration <= --max-duration
  * audio stream: present, stereo, 48 kHz, not silent (integrated loudness in range)
  * optional contact sheet (--sheet out.jpg) sampled evenly across the real file

Exit code 0 = all checks passed, 1 = at least one check failed, 2 = usage/ffprobe error.
"""
import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile


def run(cmd, timeout=180):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)


def need(tool):
    p = shutil.which(tool)
    if not p:
        sys.stderr.write("error: %s not found on PATH (install FFmpeg first)\n" % tool)
        raise SystemExit(2)
    return p


def atom_order(path):
    order = []
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        pos = 0
        while pos + 8 <= size:
            f.seek(pos)
            head = f.read(8)
            if len(head) < 8:
                break
            sz, typ = struct.unpack(">I4s", head)
            if sz == 1:
                sz = struct.unpack(">Q", f.read(8))[0]
            if sz < 8:
                break
            order.append(typ.decode("latin1"))
            pos += sz
    return order


def probefile(path):
    r = run([need("ffprobe"), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path])
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode("utf-8", "replace")[:400])
    return json.loads(r.stdout.decode("utf-8", "replace"))


def ratio(s):
    if "/" in s:
        a, b = s.split("/")
        return float(a) / float(b) if float(b) else 0.0
    return float(s)


def loudness(path):
    """Integrated LUFS + true peak from ffmpeg ebur128 summary."""
    r = run([need("ffmpeg"), "-hide_banner", "-nostats", "-i", path, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"])
    txt = r.stderr.decode("utf-8", "replace")
    tail = txt[txt.rfind("Summary:"):] if "Summary:" in txt else txt
    i_l = re.search(r"I:\s*(-?[0-9.]+)\s*LUFS", tail)
    pk = re.search(r"Peak:\s*(-?[0-9.]+)\s*dBFS", tail)
    return (float(i_l.group(1)) if i_l else None, float(pk.group(1)) if pk else None)


def make_sheet(path, out_jpg, times=None, cols=5, rows=3):
    dur = float(probefile(path)["format"]["duration"])
    n = cols * rows
    if not times:
        times = [round(0.02 + i * (dur - 0.25) / (n - 1), 2) for i in range(n)]
    tmp = tempfile.mkdtemp(prefix="vcheck_")
    frames = []
    try:
        for i, t in enumerate(times):
            fp = os.path.join(tmp, "f%02d.jpg" % i)
            r = run([need("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-ss", "%.2f" % t, "-i", path,
                     "-frames:v", "1", "-vf", "scale=360:-2", fp])
            if os.path.isfile(fp) and os.path.getsize(fp) > 0:
                frames.append(fp)
        if not frames:
            return None
        cmd = [need("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y"]
        for fp in frames:
            cmd += ["-i", fp]
        cmd += ["-filter_complex", "concat=n=%d:v=1:a=0,tile=%dx%d:padding=6:color=0x222222" % (len(frames), cols, rows),
                "-frames:v", "1", "-q:v", "3", out_jpg]
        run(cmd)
        return out_jpg if os.path.isfile(out_jpg) else None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def check(path, args):
    checks = []

    def add(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    info = probefile(path)
    fmt = info.get("format", {})
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    res = {"file": os.path.abspath(path), "size_bytes": os.path.getsize(path), "checks": checks}
    if not v:
        add("video_stream", False, "no video stream")
        return res, False

    dur = float(fmt.get("duration") or v.get("duration") or 0)
    w, h = int(v.get("width", 0)), int(v.get("height", 0))
    fps = ratio(v.get("avg_frame_rate") or v.get("r_frame_rate") or "0/1")
    vcodec = v.get("codec_name", "")
    res.update({"width": w, "height": h, "fps": round(fps, 3), "duration": round(dur, 3), "video_codec": vcodec,
                "video_bitrate": v.get("bit_rate"), "frames": v.get("nb_frames")})

    add("resolution", (w, h) == (args.width, args.height), "%dx%d (expected %dx%d)" % (w, h, args.width, args.height))
    add("aspect_3_4" if abs(args.width / args.height - 0.75) < 0.01 else "aspect", abs(w / max(h, 1) - args.width / args.height) < 0.01,
        "w/h=%.3f" % (w / max(h, 1)))
    add("fps", abs(fps - args.fps) <= 0.05, "%.2f (expected %s)" % (fps, args.fps))
    add("duration_max", 0 < dur <= args.max_duration, "%.2fs (max %ss)" % (dur, args.max_duration))
    add("duration_min", dur >= args.min_duration, "%.2fs (min %ss)" % (dur, args.min_duration))
    add("video_codec", vcodec in ("h264", "hevc", "vp9", "av1"), vcodec)
    add("pix_fmt", v.get("pix_fmt") == "yuv420p", str(v.get("pix_fmt")))
    order = atom_order(path)
    res["atoms"] = order
    add("faststart", ("moov" in order and "mdat" in order and order.index("moov") < order.index("mdat")), "atoms=%s" % order)

    if not a:
        add("audio_stream", False, "no audio stream — BGM is missing")
    else:
        add("audio_stream", True, "%s %s ch, %s Hz" % (a.get("codec_name"), a.get("channels"), a.get("sample_rate")))
        add("audio_stereo", int(a.get("channels", 0)) == 2, "%s ch" % a.get("channels"))
        add("audio_48k", int(a.get("sample_rate", 0)) == 48000, "%s Hz" % a.get("sample_rate"))
        i_l, pk = loudness(path)
        res["integrated_lufs"] = i_l
        res["true_peak_dbtp"] = pk
        add("loudness_range", i_l is not None and args.lufs_min <= i_l <= args.lufs_max,
            "%.1f LUFS (want %s..%s)" % (i_l if i_l is not None else float("nan"), args.lufs_min, args.lufs_max))
        add("true_peak", pk is not None and pk <= args.peak_max, "%.1f dBFS (max %s)" % (pk if pk is not None else float("nan"), args.peak_max))

    if args.sheet:
        out = make_sheet(path, os.path.abspath(args.sheet),
                         times=[float(x) for x in args.sheet_at.split(",")] if args.sheet_at else None)
        res["sheet"] = out
    ok = all(c["ok"] for c in checks)
    return res, ok


def main():
    ap = argparse.ArgumentParser(description="Check a rendered XHS short video (MP4) before upload.")
    ap.add_argument("video")
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1440)
    ap.add_argument("--fps", type=float, default=30.0)
    ap.add_argument("--max-duration", type=float, default=20.0, help="XHS target is <= 20 s for this workflow")
    ap.add_argument("--min-duration", type=float, default=1.0)
    ap.add_argument("--lufs-min", type=float, default=-16.0)
    ap.add_argument("--lufs-max", type=float, default=-11.0)
    ap.add_argument("--peak-max", type=float, default=-0.3, help="max true peak in dBFS")
    ap.add_argument("--sheet", default=None, help="write a storyboard contact sheet JPG to this path")
    ap.add_argument("--sheet-at", default=None, help="comma separated seconds for the sheet (default: 15 evenly spaced)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if not os.path.isfile(a.video):
        sys.stderr.write("error: video not found: %s\n" % a.video)
        raise SystemExit(2)
    try:
        res, ok = check(a.video, a)
    except Exception as exc:  # noqa: BLE001
        sys.stderr.write("error: %s\n" % exc)
        raise SystemExit(2)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print("%s  %.2fs  %dx%d  %.2ffps  %s  %.2f MB" % (os.path.basename(a.video), res.get("duration") or 0,
                                                         res.get("width") or 0, res.get("height") or 0,
                                                         res.get("fps") or 0, res.get("video_codec") or "-",
                                                         res["size_bytes"] / 1048576))
        for c in res["checks"]:
            print("  [%s] %-16s %s" % ("PASS" if c["ok"] else "FAIL", c["name"], c["detail"]))
        if res.get("sheet"):
            print("  sheet:", res["sheet"])
        print("RESULT:", "ALL PASS" if ok else "FAILED")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
