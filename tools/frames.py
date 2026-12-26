#!/usr/bin/env python3
# Copyright (c) 2026 Geoffrey Horton
# SPDX-License-Identifier: MIT
"""Save a few still frames of a script, for checking changes.

    python3 tools/frames.py SCRIPT 24,120,300 [--out DIR] [--style toon] [--resolution 360p]

Frame numbers are at 24 per second (frame 120 is 5 s in). The JPEGs go to DIR (default:
frames/ next to talkies.py), named frame_00120.jpg and so on.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import server  # noqa: E402
import talkies  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("script")
    ap.add_argument("frames", help="comma-separated frame numbers, e.g. 24,120,300")
    ap.add_argument("--out", default=os.path.join(ROOT, "frames"))
    ap.add_argument("--style", choices=["normal", "toon"])
    ap.add_argument("--resolution")
    args = ap.parse_args()
    frames = [int(f) for f in args.frames.split(",")]
    with open(args.script, encoding="utf-8") as f:
        text = f.read()
    browser = talkies.find_browser() or sys.exit("No web browser was found. Set TALKIES_BROWSER.")
    os.makedirs(args.out, exist_ok=True)
    os.makedirs(server.JOBS, exist_ok=True)
    try:
        size = server.resolution_value(args.resolution) if args.resolution else None
        plan = server.build(text, args.style, size)
    except ValueError as e:
        sys.exit(f"Script problem: {e}")
    tmp = tempfile.mkdtemp()
    try:
        bad = [f for f in frames if not 0 <= f < plan["frames"]]
        if bad:
            sys.exit(f"The movie has frames 0 to {plan['frames'] - 1}; not {bad}")
        movie = os.path.join(tmp, "m.mp4")
        err, _ = talkies.render(browser, plan, movie)
        if err:
            sys.exit(err)
        for f in frames:
            subprocess.run([server.FFMPEG, "-v", "error", "-y", "-i", movie, "-vf", f"select=eq(n\\,{f})",
                            "-frames:v", "1", os.path.join(args.out, f"frame_{f:05d}.jpg")], check=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(os.path.join(server.JOBS, plan["job"]), ignore_errors=True)
    print(f"Wrote {len(frames)} frame(s) to {args.out}")


if __name__ == "__main__":
    main()
