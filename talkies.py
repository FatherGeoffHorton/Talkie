#!/usr/bin/env python3
# Copyright (c) 2026 Geoffrey Horton
# SPDX-License-Identifier: MIT
"""Talkies: turn a screenplay text file into an animated MP4.

    python3 talkies.py script.txt                 # writes movies/<Title>.mp4
    python3 talkies.py script.txt -o spec.mp4     # choose the output file
    python3 talkies.py script.txt --open          # play it when done
    python3 talkies.py script.txt --draft         # quicker, rougher Blender render
    python3 talkies.py script.txt --style toon    # flat cartoon look with ink outlines
    python3 talkies.py script.txt --browser       # draw with a web browser instead of Blender

    python3 talkies.py --voices                   # list the voices on this computer

Works on macOS, Windows and Linux. Voices come from the computer's own speech
engine (see tts.py). Frames are drawn by Blender (found automatically, or set
TALKIES_BLENDER to its path), or by a web browser (Chrome, Edge, Opera or Firefox)
running invisibly with --browser.
ffmpeg joins frames and sound. See README.md.
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer

import server
import tts

ROOT = os.path.dirname(os.path.abspath(__file__))

def _newest_first(pattern):
    return sorted(glob.glob(pattern), reverse=True)


def _win_dirs():
    return [d for d in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
                        os.environ.get("LOCALAPPDATA")) if d]


def find_blender():
    cands = [os.environ.get("TALKIES_BLENDER", ""), shutil.which("blender") or ""]
    if sys.platform == "darwin":
        cands += ["/Applications/Blender.app/Contents/MacOS/Blender",
                  os.path.expanduser("~/Applications/Blender.app/Contents/MacOS/Blender"),
                  *_newest_first("/Volumes/*/Blender/Blender.app/Contents/MacOS/Blender"),
                  *_newest_first("/Volumes/*/Applications/Blender.app/Contents/MacOS/Blender"),
                  *_newest_first("/Volumes/*/Blender.app/Contents/MacOS/Blender")]
    elif sys.platform.startswith("win"):
        for d in _win_dirs():
            cands += _newest_first(os.path.join(d, "Blender Foundation", "Blender*", "blender.exe"))
            cands += _newest_first(os.path.join(d, "Steam", "steamapps", "common", "Blender", "blender.exe"))
    else:
        cands += ["/snap/bin/blender", "/usr/local/bin/blender",
                  *_newest_first("/opt/blender*/blender"),
                  *_newest_first(os.path.expanduser("~/blender*/blender")),
                  *_newest_first(os.path.expanduser("~/Applications/blender*/blender"))]
    return next((c for c in cands if c and os.path.isfile(c)), None)


def find_browser():
    cands = [os.environ.get("TALKIES_BROWSER", "")]
    if sys.platform == "darwin":
        cands += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                  os.path.expanduser("~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
                  "/Applications/Chromium.app/Contents/MacOS/Chromium",
                  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                  "/Applications/Firefox.app/Contents/MacOS/firefox"]
    elif sys.platform.startswith("win"):
        for d in _win_dirs():
            cands += [os.path.join(d, "Google", "Chrome", "Application", "chrome.exe"),
                      os.path.join(d, "Microsoft", "Edge", "Application", "msedge.exe")]
        cands += [os.path.join(d, "Mozilla Firefox", "firefox.exe") for d in _win_dirs()]
    else:
        cands += [shutil.which(n) or "" for n in
                  ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge",
                   "firefox")]
    return next((c for c in cands if c and os.path.isfile(c)), None)


def browser_name(path):
    """What to call the browser in messages: Chrome, Edge, Firefox, Opera and so on."""
    base = os.path.splitext(os.path.basename(path))[0].lower()
    return {"msedge": "Edge", "microsoft edge": "Edge", "google chrome": "Chrome", "google-chrome": "Chrome",
            "google-chrome-stable": "Chrome", "chromium-browser": "Chromium"}.get(base, base.title())


def open_file(path):
    if sys.platform == "darwin":
        subprocess.run(["open", path])
    elif sys.platform.startswith("win"):
        os.startfile(path)
    else:
        subprocess.run(["xdg-open", path])


_last_plain = [0.0]


def progress(n, total, started):
    """One progress line, redrawn in place in a terminal. It's cut to fit the window, because a
    line that wraps can't be redrawn: each update would leave a line behind. When the output
    isn't a terminal (a log file or a pipe), a plain line is written every 10 seconds instead."""
    rate = n / max(0.001, time.time() - started)
    left = (total - n) / rate if rate > 0 else 0
    tail = f" {n}/{total}  {rate:.1f} fps  ~{left:.0f} s left"
    if not sys.stderr.isatty():
        if n == total or time.time() - _last_plain[0] >= 10:
            _last_plain[0] = time.time()
            sys.stderr.write(f"  drawing:{tail}\n")
            sys.stderr.flush()
        return
    try:
        cols = os.get_terminal_size(sys.stderr.fileno()).columns
    except OSError:
        cols = shutil.get_terminal_size((80, 24)).columns
    cols -= 1  # writing in the last column makes some terminals wrap
    width = max(0, min(30, cols - len("  drawing [] ") - len(tail)))
    done = int(width * n / total)
    line = (f"  drawing [{'#' * done}{'.' * (width - done)}]{tail}" if width >= 5
            else f"  {n}/{total} frames, ~{left:.0f} s left")  # a very narrow window
    sys.stderr.write("\r" + line[:cols].ljust(cols))  # spaces clear anything left from a longer line
    sys.stderr.flush()


def render_blender(blender, plan, args, out):
    """Run Blender in the background, then encode. Returns (error, path)."""
    jd = os.path.join(server.JOBS, plan["job"])
    cmd = [blender, "-b", "--factory-startup", "--python", os.path.join(ROOT, "blender_render.py"), "--", jd]
    if args.draft:
        cmd.append("--draft")
    started, tail, errors = time.time(), [], []
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace")
    try:
        for line in p.stdout:
            if line.startswith("FRAME "):
                n, total = map(int, line.split()[1:3])
                if n % 4 == 0 or n == total:
                    progress(n, total, started)
            elif line.startswith("ERROR "):
                errors.append(line[6:].strip())
            else:
                tail = (tail + [line.rstrip()])[-15:]
            if time.time() - started > args.timeout:
                p.kill()
                return "Timed out.", None
        p.wait()
    except KeyboardInterrupt:
        p.kill()
        return "Cancelled.", None
    if sys.stderr.isatty():
        sys.stderr.write("\n")
    if p.returncode != 0:
        return "\n".join(errors) or ("Blender failed:\n" + "\n".join(tail)), None
    print("Encoding MP4...", file=sys.stderr)
    return None, server.finish(plan["job"], plan["frames"], out)


def render_browser(browser, plan, args, out):
    """Draw frames with a headless browser; the page asks the server to encode. Returns (error, path).
    `browser` is Chrome or a browser built on it (Edge, Chromium, Opera, Brave), or Firefox."""
    total, result, done, started = plan["frames"], {}, threading.Event(), time.time()
    server.HOOKS.update({
        "out": out,
        "frame": lambda n: progress(n + 1, total, started) if (n % 4 == 0 or n + 1 == total) else None,
        "done": lambda path: (result.update(path=path), done.set()),
        "error": lambda msg: (result.update(error=msg), done.set()),
    })
    server.Handler.quiet = True
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    profile = tempfile.mkdtemp(prefix="talkies-browser-")
    url = f"http://127.0.0.1:{httpd.server_address[1]}/render.html?job={plan['job']}"
    name, env = browser_name(browser), None
    if name == "Firefox":  # its own options; a fresh profile keeps it apart from any Firefox already open
        cmd = [browser, "--headless", "--no-remote", "--profile", profile,
               f"--window-size={plan['width']},{plan['height']}", url]
        if args.software:
            env = {**os.environ, "MOZ_WEBRENDER_SOFTWARE": "1", "LIBGL_ALWAYS_SOFTWARE": "1"}
    else:
        cmd = [browser, "--headless=new", f"--user-data-dir={profile}",
               "--no-first-run", "--no-default-browser-check", "--disable-extensions",
               "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
               *(["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] if args.software else []),
               f"--window-size={plan['width']},{plan['height']}", url]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
    try:
        deadline = time.time() + args.timeout
        while not done.wait(1):
            if proc.poll() is not None:
                result["error"] = f"{name} exited unexpectedly."
                break
            if time.time() > deadline:
                result["error"] = f"Timed out waiting for {name}."
                break
    except KeyboardInterrupt:
        result["error"] = "Cancelled."
    finally:
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
        httpd.shutdown()
        shutil.rmtree(profile, ignore_errors=True)
    if sys.stderr.isatty():
        sys.stderr.write("\n")
    return result.get("error"), result.get("path")


def check_overwrite(path):
    """If the movie already exists, ask before replacing it; exit if the answer isn't yes."""
    if os.path.isdir(path):
        sys.exit(f"{path} is a folder. Give -o a file name, such as {os.path.join(path, 'movie.mp4')}")
    if not os.path.exists(path):
        return
    how = "To keep both, change the Title or use -o to choose another file name."
    if not sys.stdin.isatty():  # nobody to ask
        sys.exit(f"{path} already exists. {how} To replace it, add --overwrite.")
    print(f"{path} already exists. Replace it? [y/N] ", end="", file=sys.stderr, flush=True)
    try:
        answer = input()
    except (EOFError, KeyboardInterrupt):
        print(file=sys.stderr)
        answer = ""
    if answer.strip().lower() not in ("y", "yes"):
        sys.exit("Stopped; nothing was changed. " + how)


def main():
    ap = argparse.ArgumentParser(description="Turn a screenplay into an animated MP4.")
    ap.add_argument("script", nargs="?", help="screenplay text file")
    ap.add_argument("--voices", action="store_true", help="list the voices on this computer and exit")
    ap.add_argument("-o", "--output", help="MP4 file to write (default: movies/<Title>.mp4)")
    ap.add_argument("--overwrite", action="store_true", help="replace the movie if it already exists, without asking")
    ap.add_argument("--open", action="store_true", help="open the movie when finished")
    ap.add_argument("--style", choices=["normal", "toon"], help="look of the movie; overrides the script's STYLE line")
    ap.add_argument("--resolution", metavar="SIZE",
                    help="picture size: 240p, 360p, 480p, 540p, 720p (default), 1080p, 1440p, 4K, or WIDTHxHEIGHT "
                         "such as 640x360; overrides the script's Resolution")
    ap.add_argument("--draft", action="store_true", help="Blender: faster, rougher render (no background blur)")
    ap.add_argument("--browser", action="store_true",
                    help="draw with a web browser (Chrome, Edge, Opera or Firefox) instead of Blender")
    ap.add_argument("--software", action="store_true", help="--browser: draw without the graphics card")
    ap.add_argument("--timeout", type=float, default=3600, help="give up after this many seconds")
    args = ap.parse_args()
    if args.voices:
        print(tts.describe())
        return
    if not args.script:
        ap.error("give a script file (or --voices)")
    if not tts.ffmpeg_path():
        sys.exit("ffmpeg wasn't found. Install it (macOS: brew install ffmpeg; Windows: winget install ffmpeg; "
                 "Linux: sudo apt install ffmpeg) and make sure it's on your PATH.")

    size = None
    if args.resolution:
        try:
            size = server.resolution_value(args.resolution)
        except ValueError as e:
            ap.error(str(e))
    with open(args.script, encoding="utf-8") as f:
        text = f.read()
    try:  # the script's [SETUP] may say where Blender or the browser is
        script = server.parse_script(text)
        server.apply_env(script["env"])
    except ValueError as e:
        sys.exit(f"Script problem: {e}")
    out = os.path.abspath(args.output) if args.output else server.movie_path(script["title"])
    if os.path.isdir(out) or not args.overwrite:
        check_overwrite(out)

    blender = None if args.browser else find_blender()
    browser = find_browser() if (args.browser or not blender) else None
    if not blender and not browser:
        sys.exit("Couldn't find Blender or a web browser (Chrome, Edge or Firefox) to draw the frames. Install Blender, "
                 "or set TALKIES_BLENDER to the full path of the Blender program.")
    os.makedirs(server.JOBS, exist_ok=True)

    t0 = time.time()
    print("Making voices...", file=sys.stderr)
    try:
        plan = server.build(text, args.style, size)
    except ValueError as e:
        sys.exit(f"Script problem: {e}")
    print(f"  {sum(1 for e in plan['timeline'] if e['type'] == 'line')} lines, {plan['width']}x{plan['height']}, "
          f"{plan['duration']:.1f} s, {len(plan['characters'])} characters "
          f"({', '.join(c['name'] + '=' + os.path.basename(c['voice']) for c in plan['characters'])})", file=sys.stderr)
    for w in plan.get("warnings", []):
        print("  note: " + w, file=sys.stderr)
    print(f"Drawing with {'Blender' if blender else browser_name(browser)}"
          f"{' (cartoon style)' if plan['style'] == 'toon' else ''}...", file=sys.stderr)

    os.makedirs(os.path.dirname(out), exist_ok=True)
    try:
        err, path = (render_blender(blender, plan, args, out) if blender
                     else render_browser(browser, plan, args, out))
    except ValueError as e:  # the MP4 couldn't be made
        err, path = str(e), None
    finally:
        shutil.rmtree(os.path.join(server.JOBS, plan["job"]), ignore_errors=True)
    if err:
        sys.exit("Rendering failed: " + err)

    print(f"Done in {time.time() - t0:.0f} s: {path}", file=sys.stderr)
    print(path)
    if args.open:
        open_file(path)


if __name__ == "__main__":
    main()
