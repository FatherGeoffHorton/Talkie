#!/usr/bin/env python3
# Copyright (c) 2026 Geoffrey Horton
# SPDX-License-Identifier: MIT
"""Render a few still frames of a script, for checking changes without making a whole movie.

    python3 tools/frames.py SCRIPT 24,120,300 [--out DIR] [--style toon] [--draft] [--browser]

Frame numbers are at 24 per second (frame 120 is 5 s in). With Blender (the default), only
the frames asked for are drawn. With --browser, the whole movie is drawn (it's fast) and the
frames are taken from it. The JPEGs go to DIR (default: frames/ next to talkies.py), named
<renderer>_<frame>.jpg, so Blender and browser versions can be compared side by side.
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
    ap.add_argument("--draft", action="store_true", help="Blender: quicker, rougher frames")
    ap.add_argument("--browser", action="store_true", help="draw with a web browser instead of Blender")
    args = ap.parse_args()
    frames = [int(f) for f in args.frames.split(",")]
    size = server.resolution_value(args.resolution) if args.resolution else None
    text = open(args.script, encoding="utf-8").read()
    os.makedirs(args.out, exist_ok=True)
    os.makedirs(server.JOBS, exist_ok=True)
    try:
        plan = server.build(text, args.style, size)
    except ValueError as e:
        sys.exit(f"Script problem: {e}")
    jd = os.path.join(server.JOBS, plan["job"])
    try:
        bad = [f for f in frames if not 0 <= f < plan["frames"]]
        if bad:
            sys.exit(f"The movie has frames 0 to {plan['frames'] - 1}; not {bad}")
        if args.browser:
            browser = talkies.find_browser() or sys.exit("No web browser was found. Set TALKIES_BROWSER.")
            movie = os.path.join(tempfile.mkdtemp(), "m.mp4")
            ns = argparse.Namespace(software=False, timeout=3600)
            err, _ = talkies.render_browser(browser, plan, ns, movie)
            if err:
                sys.exit(err)
            for f in frames:
                subprocess.run([server.FFMPEG, "-v", "error", "-y", "-i", movie, "-vf", f"select=eq(n\\,{f})",
                                "-frames:v", "1", os.path.join(args.out, f"browser_{f:05d}.jpg")], check=True)
            shutil.rmtree(os.path.dirname(movie), ignore_errors=True)
        else:
            blender = talkies.find_blender() or sys.exit("Blender wasn't found.")
            cmd = [blender, "-b", "--factory-startup", "--python", os.path.join(ROOT, "blender_render.py"),
                   "--", jd, "--frames=" + ",".join(map(str, frames))] + (["--draft"] if args.draft else [])
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            errors = [l for l in r.stdout.splitlines() + r.stderr.splitlines() if "Error" in l or l.startswith("ERROR")]
            if errors:
                sys.exit("\n".join(errors[-10:]))
            for f in frames:
                shutil.copy(os.path.join(jd, f"f{f:05d}.jpg"), os.path.join(args.out, f"blender_{f:05d}.jpg"))
    finally:
        shutil.rmtree(jd, ignore_errors=True)
    print(f"Wrote {len(frames)} frame(s) to {args.out}")


if __name__ == "__main__":
    main()
