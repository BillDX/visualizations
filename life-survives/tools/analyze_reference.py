#!/usr/bin/env python3
"""
analyze_reference.py — local video analysis pipeline for the Life Survives tribute.

Downloads a reference video with yt-dlp (if needed), pipes frames through ffmpeg
as raw RGB, and derives aggregate palette + composition statistics to inform
the tribute (Life Survives/index.html). No pixels from the video are redistributed —
only derived statistics are written to disk.

Usage:
    analyze_reference.py <url-or-path> [--interval 2.0] [--width 320]
                                        [--out ref-analysis]
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

YTDLP = Path("/opt/homebrew/bin/yt-dlp")
if not YTDLP.exists():
    YTDLP = Path.home() / "Library/Python/3.9/bin/yt-dlp"
if not YTDLP.exists():
    YTDLP = Path("yt-dlp")
FFMPEG = "ffmpeg"
FFPROBE = "ffprobe"

HUE_BUCKETS = 12  # 30°-wide buckets
HUE_NAMES = [
    "red", "orange", "yellow", "lime", "green", "teal",
    "cyan", "azure", "blue", "violet", "magenta", "pink",
]


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)


def ensure_local_file(url_or_path: str, out_dir: Path) -> Path:
    p = Path(url_or_path)
    if p.exists():
        return p
    out_dir.mkdir(parents=True, exist_ok=True)
    template = str(out_dir / "%(id)s.%(ext)s")
    print(f"[download] {url_or_path}", flush=True)
    subprocess.run(
        [
            str(YTDLP),
            "-f", "bv*[height<=480]+ba/b[height<=480]/b",
            "--merge-output-format", "mp4",
            "-o", template,
            url_or_path,
        ],
        check=True,
    )
    # Find newest .mp4 in out_dir
    mp4s = sorted(out_dir.glob("*.mp4"), key=lambda x: x.stat().st_mtime, reverse=True)
    if not mp4s:
        raise RuntimeError("yt-dlp finished but no .mp4 produced")
    return mp4s[0]


def probe_duration(path: Path) -> float:
    res = run([
        FFPROBE, "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1",
        str(path),
    ])
    return float(res.stdout.strip())


def analyze_frame(buf: bytes, w: int, h: int) -> dict:
    # buf is w*h*3 bytes of rgb24
    n = w * h
    # Global stats
    r_sum = g_sum = b_sum = 0
    dark = bright = colorful = 0
    hues = [0] * HUE_BUCKETS

    # 3x3 regions
    rw = w // 3
    rh = h // 3
    regions = []
    for ry in range(3):
        for rx in range(3):
            rr = gg = bb = 0
            rn = rdark = 0
            for y in range(ry * rh, (ry + 1) * rh, 2):
                row = y * w
                for x in range(rx * rw, (rx + 1) * rw, 2):
                    i = (row + x) * 3
                    R, G, B = buf[i], buf[i + 1], buf[i + 2]
                    rr += R; gg += G; bb += B; rn += 1
                    if (R + G + B) // 3 < 50:
                        rdark += 1
            regions.append({
                "avg": [rr // rn, gg // rn, bb // rn],
                "dark_pct": round(rdark / rn * 100),
            })

    # Global sweep (every 4th pixel for speed)
    for p in range(0, n, 4):
        i = p * 3
        R, G, B = buf[i], buf[i + 1], buf[i + 2]
        r_sum += R; g_sum += G; b_sum += B
        L = (R + G + B) // 3
        if L < 40:
            dark += 1
        elif L > 215:
            bright += 1
        mx = R if R >= G and R >= B else (G if G >= B else B)
        mn = R if R <= G and R <= B else (G if G <= B else B)
        c = mx - mn
        if c > 40:
            colorful += 1
            if mx == R:
                h_raw = ((G - B) / c) % 6
            elif mx == G:
                h_raw = (B - R) / c + 2
            else:
                h_raw = (R - G) / c + 4
            h_deg = (h_raw * 60 + 360) % 360
            hues[int(h_deg // 30) % HUE_BUCKETS] += 1

    total_sampled = n // 4
    return {
        "avg_rgb": [r_sum // total_sampled, g_sum // total_sampled, b_sum // total_sampled],
        "dark_pct": round(dark / total_sampled * 100, 1),
        "bright_pct": round(bright / total_sampled * 100, 1),
        "colorful_pct": round(colorful / total_sampled * 100, 1),
        "hues": {name: hues[i] for i, name in enumerate(HUE_NAMES)},
        "dominant_hue": HUE_NAMES[max(range(HUE_BUCKETS), key=lambda i: hues[i])],
        "regions": regions,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", help="YouTube URL or local video path")
    ap.add_argument("--interval", type=float, default=2.0,
                    help="seconds between sampled frames (default 2.0)")
    ap.add_argument("--width", type=int, default=320,
                    help="sample frame width in px (default 320)")
    ap.add_argument("--out", default="ref-analysis",
                    help="output directory relative to this script's parent folder")
    args = ap.parse_args()

    here = Path(__file__).resolve().parent.parent
    out_dir = here / args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    source_file = ensure_local_file(args.source, out_dir)
    duration = probe_duration(source_file)
    print(f"[probe] {source_file.name}  {duration:.1f}s", flush=True)

    # Figure out sampled height so aspect stays intact (even number for yuv compat)
    probe = run([
        FFPROBE, "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "csv=p=0",
        str(source_file),
    ]).stdout.strip().split(",")
    src_w, src_h = int(probe[0]), int(probe[1])
    w = args.width
    h = max(2, int(round(args.width * src_h / src_w)) & ~1)

    fps_filter = f"fps=1/{args.interval},scale={w}:{h}"
    cmd = [
        FFMPEG, "-v", "error",
        "-i", str(source_file),
        "-vf", fps_filter,
        "-f", "rawvideo",
        "-pix_fmt", "rgb24",
        "pipe:1",
    ]
    print(f"[extract] every {args.interval}s → {w}×{h}", flush=True)

    frame_bytes = w * h * 3
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    assert proc.stdout is not None

    frames = []
    t = 0.0
    while True:
        chunk = proc.stdout.read(frame_bytes)
        if len(chunk) < frame_bytes:
            break
        stats = analyze_frame(chunk, w, h)
        stats["t"] = round(t, 2)
        frames.append(stats)
        t += args.interval
    proc.wait()

    if not frames:
        print("[error] no frames extracted", file=sys.stderr)
        return 1

    # Aggregate
    n = len(frames)
    agg_hues = {name: sum(f["hues"][name] for f in frames) for name in HUE_NAMES}
    total_hue = sum(agg_hues.values()) or 1
    hue_pct = {k: round(v / total_hue * 100, 1) for k, v in agg_hues.items()}
    avg_avg = [sum(f["avg_rgb"][i] for f in frames) // n for i in range(3)]

    summary = {
        "source": str(source_file.name),
        "duration_s": duration,
        "frame_interval_s": args.interval,
        "sampled_frames": n,
        "sample_size_px": [w, h],
        "aspect": round(src_w / src_h, 3),
        "overall_avg_rgb": avg_avg,
        "avg_dark_pct": round(sum(f["dark_pct"] for f in frames) / n, 1),
        "avg_bright_pct": round(sum(f["bright_pct"] for f in frames) / n, 1),
        "avg_colorful_pct": round(sum(f["colorful_pct"] for f in frames) / n, 1),
        "hue_distribution_pct": hue_pct,
        "dominant_hue_overall": max(hue_pct, key=hue_pct.get),
    }

    # Find notable frames: most colorful, most dark, most bright, most pink, most orange
    def pick_by(key, frames=frames, top=True):
        return sorted(frames, key=lambda f: f.get(key, 0), reverse=top)[0]["t"]
    def pick_hue(h):
        return sorted(frames, key=lambda f: f["hues"][h], reverse=True)[0]["t"]

    summary["notable_moments"] = {
        "peak_bloom_t": pick_by("colorful_pct"),
        "bare_t": pick_by("dark_pct"),
        "brightest_t": pick_by("bright_pct"),
        "most_orange_t": pick_hue("orange"),
        "most_pink_t": pick_hue("pink"),
        "most_yellow_t": pick_hue("yellow"),
    }

    # Save peak-bloom stills for visual flower-shape study (not redistributed;
    # local reference only, lives under the gitignored ref-analysis/).
    frames_dir = out_dir / f"{source_file.stem}_frames"
    frames_dir.mkdir(exist_ok=True)
    for label, t in summary["notable_moments"].items():
        label_short = label.replace("_t", "")
        out_img = frames_dir / f"{label_short}_t{int(t)}.jpg"
        subprocess.run(
            [FFMPEG, "-y", "-v", "error", "-ss", str(t), "-i", str(source_file),
             "-frames:v", "1", "-vf", "scale=960:-2", "-q:v", "3", str(out_img)],
            check=False,
        )
    summary["peak_frames_dir"] = str(frames_dir.relative_to(here.parent))

    json_path = out_dir / f"{source_file.stem}.summary.json"
    csv_path = out_dir / f"{source_file.stem}.frames.csv"
    json_path.write_text(json.dumps(summary, indent=2))
    with open(csv_path, "w") as f:
        f.write("t,avg_r,avg_g,avg_b,dark_pct,bright_pct,colorful_pct,dominant_hue,"
                + ",".join(f"h_{n}" for n in HUE_NAMES) + "\n")
        for fr in frames:
            f.write(
                f"{fr['t']},{fr['avg_rgb'][0]},{fr['avg_rgb'][1]},{fr['avg_rgb'][2]},"
                f"{fr['dark_pct']},{fr['bright_pct']},{fr['colorful_pct']},"
                f"{fr['dominant_hue']},"
                + ",".join(str(fr['hues'][n]) for n in HUE_NAMES) + "\n"
            )

    # Human digest
    print()
    print(f"== {source_file.name} ==")
    print(f"  duration     {duration:.1f}s  aspect {summary['aspect']}")
    print(f"  frames       {n}")
    print(f"  avg RGB      {avg_avg}")
    print(f"  dark/bright/colorful  "
          f"{summary['avg_dark_pct']}% / {summary['avg_bright_pct']}% / "
          f"{summary['avg_colorful_pct']}%")
    print(f"  hue mix (% of colorful pixels):")
    for name, pct in sorted(hue_pct.items(), key=lambda x: -x[1]):
        if pct >= 0.5:
            print(f"    {name:>8s}  {pct:5.1f}%")
    print(f"  notable moments:")
    for k, v in summary["notable_moments"].items():
        print(f"    {k:<18s} t = {v}s")
    print()
    print(f"  wrote {json_path.relative_to(here.parent)}")
    print(f"  wrote {csv_path.relative_to(here.parent)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
