#!/usr/bin/env python3
# Copyright (c) 2026 Geoffrey Horton
# SPDX-License-Identifier: MIT
"""Talkies: a tiny script-to-cartoon movie maker.

Run:  python3 server.py   then open http://localhost:8765

The server does the parts a browser can't:
  * parses the screenplay
  * makes each line's voice (tts.py: macOS, Windows or Linux voices)
  * measures loudness so the browser knows when mouths open
  * collects rendered frames and joins them with the audio into an MP4 (ffmpeg)
The browser (web/) draws the 3D scene with Three.js.
"""
import json
import os
import re
import subprocess
import sys
import uuid
import wave
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

import numpy as np

import tts

ROOT = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(ROOT, "web")
JOBS = os.path.join(ROOT, "jobs")
MOVIES = os.path.join(ROOT, "movies")
FPS = 24
RATE = 48000  # divides evenly into 24 fps
FFMPEG = tts.ffmpeg_path() or "ffmpeg"

DEFAULT_RATE = 165  # words per minute; a little slower than usual, for clarity
DEFAULT_COLORS = ["#3b7dd8", "#d9534f", "#5cb85c", "#9b59b6", "#f0ad4e", "#16a085"]
SETS = ["room", "park", "lab", "beach"]
STYLES = ["normal", "toon"]
STYLE_ALIASES = {"cartoon": "toon", "cel": "toon", "celshaded": "toon", "3d": "normal", "default": "normal"}
SET_ALIASES = {"livingroom": "room", "computerlab": "lab", "seaside": "beach"}
# Gestures and how long each lasts, in seconds. web/movie.js gets these lengths from the plan.
GESTURE_LEN = {"wave": 1.6, "point": 1.4, "shrug": 1.3, "nod": 1.1, "shake": 1.2, "facepalm": 2.0, "armsup": 1.6,
               "think": 2.2, "thumbsup": 1.8, "sad": 2.4, "bow": 1.8, "laugh": 2.0}
GESTURES = set(GESTURE_LEN) | {"none"}
EVERYONE = {"all", "everyone", "everybody"}
LEAD_IN, GAP, TAIL = 0.7, 0.3, 1.2
# "Pam: Hello." or "Gary and Pam: Hello.": the names before the colon, and the words after it
SPEAKERS = re.compile(r"([A-Za-z][\w\-']*(?:(?:\s*[,&]\s*|\s+)[A-Za-z][\w\-']*)*)\s*:\s*(.*)")

HOOKS = {}  # set by talkies.py: frame(n), done(path), error(msg), out(path)


# ---------------------------------------------------------------- parsing
SHOTS = {"WIDE", "TWO", "CLOSE", "OVER", "LOW", "HIGH", "AUTO"}
SHOT_ALIASES = {"CLOSEUP": "CLOSE", "TWOSHOT": "TWO", "TWO SHOT": "TWO", "CLOSE UP": "CLOSE"}
DEFAULT_SKINS = ["#f1c9a5", "#c68b59", "#e8b48a", "#8d5a3b"]
DEFAULT_HAIR = ["#4a3020", "#1f1a17", "#8a3b22", "#2e2018"]
SKIN_COLORS = {"light": "#f1c9a5", "fair": "#f5d6bc", "tan": "#d9a273", "brown": "#a86b45",
               "dark": "#6b4226", "medium": "#c68b59"}
HAIR_COLORS = {"brown": "#4a3020", "black": "#1f1a17", "gray": "#8e8e8e", "grey": "#8e8e8e",
               "red": "#a5432a", "blond": "#d8b45a", "blonde": "#d8b45a", "white": "#e8e8e8",
               "auburn": "#7a3520"}
STANDARD_COLORS = {"red": "#d9534f", "orange": "#ef8a3c", "yellow": "#f0c93c", "green": "#5cb85c",
                   "blue": "#3b7dd8", "purple": "#9b59b6", "pink": "#e88aaa", "brown": "#8a5a3c",
                   "black": "#2a2a2e", "white": "#f2f2f2", "gray": "#8e9399", "grey": "#8e9399",
                   "navy": "#2c3e70", "teal": "#16a085", "maroon": "#7d2a33", "gold": "#d4a531",
                   "tan": "#d2b48c", "beige": "#e6d8b8", "olive": "#7d8a3c", "cyan": "#3cb8d8",
                   "violet": "#8e6ad8", "crimson": "#b8283c", "lavender": "#b8a6e0", "silver": "#c0c4c8"}
HATS = ["none", "cap", "top", "bow", "beanie"]
OUTFITS = ["normal", "robes"]
SECTIONS = ("SETUP", "CHARACTER", "SCRIPT")
# Settings that [SETUP] may give in place of environment variables
ENV_KEYS = {"talkiesbrowser": "TALKIES_BROWSER", "browser": "TALKIES_BROWSER",
            "talkiestts": "TALKIES_TTS", "tts": "TALKIES_TTS",
            "talkiespiper": "TALKIES_PIPER", "piper": "TALKIES_PIPER"}
TTS_ENGINES = {"say": "macOS", "sapi": "Windows", "espeak": None}
DEFAULT_SIZE = (1280, 720)
RESOLUTIONS = {"240p": (426, 240), "360p": (640, 360), "480p": (854, 480), "540p": (960, 540),
               "720p": (1280, 720), "hd": (1280, 720), "1080p": (1920, 1080), "fullhd": (1920, 1080),
               "1440p": (2560, 1440), "2160p": (3840, 2160), "4k": (3840, 2160)}


def resolution_value(text, n=None):
    """(width, height) for "480p", "4K" or "640x360". Sizes are rounded down to even numbers,
    which the MP4 video format needs."""
    where = f"Line {n}: " if n else ""
    v = re.sub(r"\s+", "", str(text).lower())
    if v in RESOLUTIONS:
        return RESOLUTIONS[v]
    m = re.fullmatch(r"(\d+)[x×*](\d+)", v)
    if not m:
        raise ValueError(f"{where}Resolution should be a size like 640x360, or one of: 240p, 360p, 480p, 540p, "
                         f"720p, 1080p, 1440p, 4K; not '{text}'")
    w, h = int(m.group(1)) // 2 * 2, int(m.group(2)) // 2 * 2
    if not (128 <= w <= 3840 and 96 <= h <= 2160):
        raise ValueError(f"{where}Resolution {text} is out of range: width 128 to 3840, height 96 to 2160.")
    if not 0.5 <= w / h <= 3:
        raise ValueError(f"{where}Resolution {text} is too narrow or too wide; keep width/height between 1:2 and 3:1.")
    return w, h
_ENV_BEFORE = {}  # what the environment held before a script changed it


def strip_comments(text):
    """Remove /* block */ comments, and # or // comments that start a line or follow a space.
    A backslash before # makes it a plain #."""
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        m = re.search(r"=\s*#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", line)
        if m:
            raise ValueError(f"Line {n}: # starts a comment. Write hex colors with 0x: 0x{m.group(1)}")
        line = re.sub(r"(^|\s)//.*", "", line)
        line = re.sub(r"(^|\s)(?<!\\)#.*", "", line)
        out.append(line.replace("\\#", "#").strip())
    return out


def color_value(value, names, what, n):
    """A named color from `names`, or a hex code written 0x3b7dd8 (or 0x38d)."""
    v = value.strip().lower()
    if v in names:
        return names[v]
    m = re.fullmatch(r"0x([0-9a-f]{3}|[0-9a-f]{6})", v)
    if m:
        h = m.group(1)
        return "#" + ("".join(c * 2 for c in h) if len(h) == 3 else h)
    raise ValueError(f"Line {n}: unknown {what} '{value}'. Use a hex code like 0x3b7dd8 or one of: "
                     + ", ".join(sorted(set(names))))


def camera_of(text):
    """("CLOSE", "Pam") for "CLOSEUP Pam", ("TWO", "") for "two shot"; None if not a camera."""
    t = " ".join(text.split())
    up = t.upper()
    for alias, shot in sorted(SHOT_ALIASES.items(), key=lambda a: -len(a[0])):
        if up == alias or up.startswith(alias + " "):
            return shot, t[len(alias):].strip()
    word = up.split(" ")[0] if up else ""
    if word in SHOTS:
        return word, t[len(word):].strip() if word != "TWO" else ""
    return None


def gesture_of(text):
    g = re.sub(r"[\s_\-]", "", text.lower())
    return g if g in GESTURES else None


def gesture_who(text):
    """("bow", ["ALL"]) for "bow all", ("wave", ["Gary", "Pam"]) for "wave Gary and Pam",
    ("nod", None) for a bare "nod" (the speaker does it); None if it isn't a gesture."""
    words = text.replace(",", " , ").split()
    for k in range(len(words), 0, -1):  # longest gesture name first, so "thumbs up" is one gesture
        g = gesture_of(" ".join(words[:k]))
        if g:
            names = [w for w in words[k:] if w != "," and w.lower() not in ("and", "&")]
            if not names:
                return g, None
            return g, ["ALL" if w.lower() in EVERYONE else w for w in names]
    return None


def look_of(text):
    """"Pam" for "look Pam" or "look at Pam" ("" if no name is given); None if it isn't a LOOK."""
    m = re.fullmatch(r"looks?(?:\s+at)?(?:\s+(.*))?", text.strip(), re.I)
    return (m.group(1) or "").strip() if m else None


def balloon_of(text, n):
    """The words in "balloon Hello there" as they were typed; None if it isn't a BALLOON."""
    m = re.fullmatch(r"balloon\b\s*:?\s*(.*)", text.strip(), re.I)
    if m and not m.group(1):
        raise ValueError(f"Line {n}: [BALLOON] needs some words, e.g. [BALLOON Hello!]")
    return m.group(1) if m else None


def pause_of(text, n):
    """Seconds for "pause 1.5" (1 if no number is given); None if it isn't a PAUSE."""
    words = text.split()
    if not words or words[0].upper() != "PAUSE":
        return None
    try:
        secs = float(" ".join(words[1:]) or 1)
    except ValueError:
        raise ValueError(f"Line {n}: PAUSE needs a number of seconds")
    return max(0.0, min(secs, 30))


def names_in(text, names):
    """The cast members in "Gary", "Gary and Pam", "Gary, Pam" or "ALL", and any names not in the cast."""
    by_lower = {x.lower(): x for x in names}
    found, unknown = [], []
    for w in re.split(r"[\s,&]+", text.strip()):
        if w.lower() in by_lower:
            found.append(by_lower[w.lower()])
        elif w.lower() in EVERYONE:
            found += names
        elif w.lower() != "and":
            unknown.append(w)
    return list(dict.fromkeys(found)), unknown


def speakers(line):
    """Everyone who speaks a line. "who" is the first one named; "with" is anyone speaking along
    (names in the script's events; in the plan's timeline, with their mouth movements too)."""
    return [line["who"]] + [w if isinstance(w, str) else w["who"] for w in line.get("with", [])]


def parse_dialogue(who, said, n):
    """One line of dialogue, spoken by everyone in the list `who`. [Camera], [gesture] (or (gesture)),
    [LOOK Name], [BALLOON words] and [PAUSE n] markers may sit anywhere; they take effect at that point
    in the line. Other (stage directions) aren't spoken.
    Each marker's place is "part", how many pauses come before it, and "pos", the characters spoken before it."""
    spoken, gestures, cuts, looks, pauses, balloons = "", [], [], [], [], []
    for m in re.finditer(r"\[([^\]]*)\]|\(([^)]*)\)|([^\[(]+|[\[(])", said):
        if m.group(3) is not None:
            spoken += m.group(3)
            continue
        inner = m.group(1) if m.group(1) is not None else m.group(2)
        at = {"pos": len(" ".join(spoken.split())), "part": len(pauses)}
        words = balloon_of(inner, n) if m.group(1) is not None else None
        if words is not None:
            balloons.append({"text": words, **at, "line": n})
            continue
        g = gesture_of(inner)  # (wave) or [wave]: the speaker does it
        if g:
            gestures.append({"name": g, **at, "who": list(who)})
            continue
        gw = gesture_who(inner) if m.group(1) is not None else None  # [bow ALL], [wave Gary Pam]
        if gw:
            gestures.append({"name": gw[0], **at, "who": gw[1], "line": n})
            continue
        if m.group(1) is None:
            continue  # a stage direction in parentheses: not spoken
        cam = camera_of(inner)
        if cam:
            cuts.append({"shot": cam[0], "target": cam[1], **at})
            continue
        look = look_of(inner)
        if look is not None:
            looks.append({"to": look, **at, "line": n})
            continue
        secs = pause_of(inner, n)
        if secs is not None:
            pauses.append({"secs": secs, "pos": at["pos"]})
            continue
        raise ValueError(f"Line {n}: '[{inner}]' isn't a camera shot or gesture. Cameras: WIDE, TWO SHOT, "
                         "CLOSEUP, OVER, LOW, HIGH, AUTO. Gestures: " + ", ".join(sorted(GESTURES - {"none"}))
                         + ". Or LOOK and a name, for who the speaker looks at; PAUSE; or BALLOON and some words.")
    text = " ".join(spoken.split())
    if not text:
        hint = f" For a balloon without speech, write  [BALLOON {who[0]}: Hello!]  on its own line." if balloons else ""
        raise ValueError(f"Line {n}: {' and '.join(who)} {'have' if len(who) > 1 else 'has'} nothing to say.{hint}")
    line = {"type": "line", "who": who[0], "text": text, "gestures": gestures, "cuts": cuts, "looks": looks,
            "pauses": pauses, "balloons": balloons}
    return {**line, "with": who[1:]} if len(who) > 1 else line


def standalone(line, n):
    """A line that's all one marker, such as [CAMERA], [PAUSE n] or [bow ALL]; None if it isn't."""
    m = re.fullmatch(r"\[(.+)\]", line)
    if not m:
        return None
    inner = m.group(1).strip()
    secs = pause_of(inner, n)
    if secs is not None:
        return {"type": "pause", "secs": secs}
    words = balloon_of(inner, n)
    if words is not None:  # a silent balloon: the movie waits while it's read
        return {"type": "action", "gestures": [], "balloons": [{"text": words, "line": n}]}
    cam = camera_of(inner)
    if not cam:
        gw = gesture_who(inner)
        if gw and gw[1]:  # [bow ALL] on its own line: they do it together, and the movie waits for it
            return {"type": "action", "gestures": [{"name": gw[0], "who": gw[1], "line": n}]}
        if gw:
            raise ValueError(f"Line {n}: say who does it, e.g.  [{inner} ALL]  or  [{inner} Pam],"
                             f"  or put it inside a line:  Pam: [{inner}] Hello.")
        if look_of(inner) is not None:
            raise ValueError(f"Line {n}: put [{inner}] inside the speaker's line, e.g.  Pam: [LOOK Gary] Hello.")
        raise ValueError(f"Line {n}: unknown camera '{inner}'")
    return {"type": "camera", "shot": cam[0], "target": cam[1]}


def make_character(o, i, line_of):
    """Fill in a character's look and voice from its options (lower-case keys).
    line_of(key) gives the script line a setting came from, for error messages."""
    n = line_of("sex")
    sex = (o.get("sex") or "").strip().lower()
    sex = {"male": "m", "female": "f", "man": "m", "woman": "f"}.get(sex, sex)
    if sex not in ("", "m", "f"):
        raise ValueError(f"Line {n}: Sex should be M or F, not '{o['sex']}'")
    n = line_of("hat")
    hat = (o.get("hat") or "none").strip().lower()
    hat = {"tophat": "top", "baseballcap": "cap", "hairbow": "bow", "knitcap": "beanie", "woolyhat": "beanie"}.get(re.sub(r"[\s_\-]", "", hat), hat)
    if hat not in HATS:
        raise ValueError(f"Line {n}: Hat should be one of {', '.join(HATS)}; not '{o['hat']}'")
    n = line_of("outfit")
    outfit = (o.get("outfit") or "normal").strip().lower()
    outfit = {"robe": "robes", "regular": "normal", "default": "normal"}.get(outfit, outfit)
    if outfit not in OUTFITS:
        raise ValueError(f"Line {n}: Outfit should be normal or robes, not '{o['outfit']}'")
    n = line_of("hair")
    hair = (o.get("hair") or "").strip().lower()
    if hair in ("none", "bald", "no"):
        hair = "none"
    else:
        hair = color_value(hair, HAIR_COLORS, "hair color", n) if hair else DEFAULT_HAIR[i % len(DEFAULT_HAIR)]
    n = line_of("speed")
    rate = o.get("speed") or DEFAULT_RATE
    try:
        rate = int(float(rate))
    except ValueError:
        raise ValueError(f"Line {n}: Speed should be words per minute, like 165")
    if not 60 <= rate <= 400:
        raise ValueError(f"Line {n}: Speed {rate} is out of range; use 60 to 400 words per minute.")
    color = o.get("outfitcolor")
    if color:
        color = color_value(color, STANDARD_COLORS, "outfit color", line_of("outfitcolor"))
    extra = {}  # CapColor, BowColor: when not given, movie.js uses the outfit color
    for key, label in (("capcolor", "cap color"), ("bowcolor", "bow color")):
        if o.get(key):
            extra[key.replace("color", "_color")] = color_value(o[key], STANDARD_COLORS, label, line_of(key))
    skin = o.get("skin")
    if skin:
        skin = color_value(skin, SKIN_COLORS, "skin color", line_of("skin"))
    return {
        "name": o["name"],
        "voice": o.get("voice") or None,  # chosen in build(), from what this computer has
        "sex": sex,
        "color": color or DEFAULT_COLORS[i % len(DEFAULT_COLORS)],
        "hat": hat,
        "skin": skin or DEFAULT_SKINS[i % 4],
        "hair": hair,
        "outfit": outfit,
        "rate": rate,
        **extra,
    }


# What each section's settings may be called (lower case, without spaces or _), and what they mean.
SETTINGS = {"SETUP": {"title": "title", "setting": "set", "set": "set", "style": "style",
                      "resolution": "resolution", "size": "resolution", **ENV_KEYS},
            "CHARACTER": {"name": "name", "sex": "sex", "skin": "skin", "hair": "hair", "hat": "hat",
                          "outfit": "outfit", "outfitcolor": "outfitcolor", "color": "outfitcolor",
                          "capcolor": "capcolor", "bowcolor": "bowcolor",
                          "voice": "voice", "speed": "speed", "rate": "speed"}}
# The names listed when a script uses one that doesn't exist
SETTING_NAMES = {"SETUP": "Resolution, Setting, Style, TALKIES_BROWSER, TALKIES_PIPER, TALKIES_TTS, Title",
                 "CHARACTER": "BowColor, CapColor, Hair, Hat, Name, Outfit, OutfitColor, Sex, Skin, Speed, Voice"}


def read_setting(section, line, n):
    """("hat", "cap") for the line "Hat = cap". The first part is one of the meanings in SETTINGS."""
    m = re.fullmatch(r"([A-Za-z][\w ]*?)\s*[=:]\s*(.*)", line)
    if not m:
        raise ValueError(f"Line {n}: in [{section}], write settings like  Name = value")
    k = re.sub(r"[\s_]", "", m.group(1).lower())
    v = m.group(2).strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        v = v[1:-1]
    if section == "SETUP" and k in ("blender", "talkiesblender"):
        return "blender", v
    if k not in SETTINGS[section]:
        raise ValueError(f"Line {n}: [{section}] has no setting '{m.group(1)}'. Settings: {SETTING_NAMES[section]}")
    k = SETTINGS[section][k]
    if k == "TALKIES_TTS" and v and v.lower() not in TTS_ENGINES:
        raise ValueError(f"Line {n}: TALKIES_TTS should be say, sapi or espeak, not '{v}'")
    if k == "resolution":
        v = resolution_value(v, n) if v else None
    return k, v


def one_of(value, allowed, aliases, what):
    """The set or style a script asked for, whatever its spacing and capitals."""
    v = re.sub(r"[\s_\-]", "", value.lower())
    v = aliases.get(v, v)
    if v not in allowed:
        raise ValueError(f"Unknown {what} '{value}'. Try: " + ", ".join(allowed))
    return v


def parse_sections(lines):
    """[SETUP] key = value lines, a [CHARACTER] section per character, then [SCRIPT] with the
    dialogue. Returns what parse_script() does, before the names in the dialogue are checked."""
    setup, chars, events, section, cur = {}, [], [], None, None
    env, notes = {}, []

    def check_name(c):
        if c is None:
            return
        if not c.get("name"):
            raise ValueError(f"Line {c['_line']}: this [CHARACTER] has no Name.")
        n = c["_lines"]["name"]
        if not re.fullmatch(r"[A-Za-z][\w\-']*", c["name"]):
            raise ValueError(f"Line {n}: a Name must be one word, not '{c['name']}'.")
        if sum(1 for x in chars if x.get("name", "").lower() == c["name"].lower()) > 1:
            raise ValueError(f"Line {n}: there are two characters called {c['name']}.")

    for n, line in enumerate(lines, 1):
        if not line:
            continue
        m = re.fullmatch(r"\[\s*(\w+)\s*\]", line)
        if m and m.group(1).upper() in SECTIONS:
            check_name(cur if section == "CHARACTER" else None)
            if section is None and m.group(1).upper() != "SETUP":
                raise ValueError(f"Line {n}: a script starts with [SETUP], before [{m.group(1).upper()}].")
            section = m.group(1).upper()
            if section == "SETUP" and (setup or chars or events):
                raise ValueError(f"Line {n}: [SETUP] should come first, and only once.")
            if section == "CHARACTER":
                cur = {"_line": n}
                chars.append(cur)
            continue
        if section is None:
            raise ValueError(f"Line {n}: a script starts with [SETUP]. Found \"{line}\" before it.")
        if section in SETTINGS:
            k, v = read_setting(section, line, n)
            if k == "blender":
                notes.append(f"Line {n}: Talkies no longer uses Blender, so this setting is ignored. You can delete it.")
            elif k in ENV_KEYS.values():
                env[k] = v
            elif section == "SETUP":
                setup[k] = v
            else:
                cur[k] = v
                cur.setdefault("_lines", {})[k] = n
            continue
        if section == "SCRIPT" and cur is not None:
            check_name(cur)
            cur = None
        ev = standalone(line, n)
        if ev:
            events.append(ev)
            continue
        m = SPEAKERS.fullmatch(line)
        if not m:
            raise ValueError(f"Line {n}: I don't understand \"{line}\". Dialogue looks like  Name: Hello.")
        who, unknown = names_in(m.group(1), [c["name"] for c in chars])
        if unknown or not who:
            raise ValueError(f"Line {n}: {(unknown or [m.group(1)])[0]} has no [CHARACTER] section.")
        events.append(parse_dialogue(who, m.group(2), n))
    if section is None:
        raise ValueError("The script is empty.")
    if section == "CHARACTER":
        check_name(cur)
    characters = []
    for i, c in enumerate(chars):
        lines_of = c.get("_lines", {})
        characters.append(make_character(c, i, lambda k, L=lines_of, d=c["_line"]: L.get(k, d)))
    return {"title": setup.get("title") or "Untitled",
            "set": one_of(setup.get("set", "room"), SETS, SET_ALIASES, "setting"),
            "style": one_of(setup.get("style", "normal"), STYLES, STYLE_ALIASES, "style"),
            "resolution": setup.get("resolution"), "characters": characters, "events": events,
            "env": env, "notes": notes}


def apply_env(env):
    """Use a script's TALKIES_* settings for this run. A program path this computer doesn't
    have, or a speech engine it can't run, is skipped with a note, so scripts can move between
    computers. Returns the notes."""
    for k, v in _ENV_BEFORE.items():  # undo the last script's settings (the previewer runs many)
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    _ENV_BEFORE.clear()
    notes = []
    for k, v in env.items():
        if not v:
            continue
        if k == "TALKIES_TTS":
            v = v.lower()
            need = TTS_ENGINES[v]
            ok = (need == "macOS" and tts.IS_MAC) or (need == "Windows" and tts.IS_WIN) or \
                 (v == "espeak" and tts.Espeak()._exe())
            if not ok:
                notes.append(f"TALKIES_TTS = {v} can't be used on this computer; choosing a speech engine as usual.")
                continue
        elif not (os.path.isfile(os.path.expanduser(v)) or os.path.isdir(os.path.expanduser(v))):
            notes.append(f"{k} = {v} isn't on this computer; looking for it as usual.")
            continue
        _ENV_BEFORE[k] = os.environ.get(k)
        os.environ[k] = os.path.expanduser(v) if k != "TALKIES_TTS" else v
    return notes


def resolve_looks(events, names):
    """Turn the names in [LOOK Pam] into cast names. A speaker who carries on in the next line
    keeps looking at the same person: that line gets "carry". It goes for everyone speaking the line."""
    by_lower = {x.lower(): x for x in names}
    prev = None
    for e in (e for e in events if e["type"] == "line"):
        for k in e["looks"]:
            to = by_lower.get(k["to"].lower())
            if not to:
                what = f"[LOOK {k['to']}] names someone who isn't in the cast" if k["to"] else \
                    "[LOOK] needs a name, e.g. [LOOK " + next((x for x in names if x not in speakers(e)), names[0]) + "]"
                raise ValueError(f"Line {k['line']}: {what}. The cast is: {', '.join(names)}.")
            if to in speakers(e):
                raise ValueError(f"Line {k['line']}: {to} can't look at {to}. Name another character.")
            k["to"] = to
        if prev and set(speakers(e)) <= set(speakers(prev)):
            e["carry"] = prev["looks"][-1]["to"] if prev["looks"] else prev["carry"]
        else:
            e["carry"] = None
        prev = e


def place(marker):
    """Where a marker sits in its line, for comparing with others; (0, 0) is the very start."""
    return marker.get("part", 0), marker.get("pos", 0)


def looking_at(line, where=(0, 0)):
    """Who [LOOK] has the speaker looking at, at a place() in a line; None if it doesn't say."""
    return next((k["to"] for k in reversed(line["looks"]) if place(k) <= where), line["carry"])


def fill_targets(events, names):
    """Shots that need a character but name none get one from the dialogue around them."""
    lines = [i for i, e in enumerate(events) if e["type"] == "line"]

    def speaker_after(i):
        return next((events[j]["who"] for j in lines if j >= i), None)

    def listener_near(i, talking):
        def others(js):  # someone who speaks one of these lines and isn't speaking now
            return [x for j in js for x in speakers(events[j]) if x not in talking]
        return (others([j for j in reversed(lines) if j < i]) or others([j for j in lines if j > i])
                or [x for x in names if x not in talking] or [x for x in names if x != talking[0]] or talking)[0]

    for i, e in enumerate(events):
        shots = [e] if e["type"] == "camera" else e.get("cuts", []) if e["type"] == "line" else []
        for s in shots:
            if s["target"]:
                match = {x.lower(): x for x in names}.get(s["target"].lower())
                if not match:
                    raise ValueError(f"The camera shot [{s['shot']} {s['target']}] names someone who isn't in the cast.")
                s["target"] = match
            elif s["shot"] in ("CLOSE", "LOW", "OVER"):
                who = e["who"] if e["type"] == "line" else speaker_after(i)
                if who and s["shot"] == "OVER":
                    line = e if e["type"] == "line" else next(events[j] for j in lines if j >= i)
                    who = looking_at(line, place(s)) or listener_near(i, speakers(line))
                s["target"] = who or names[0]


def resolve_doers(events, names):
    """Turn the names in [bow ALL] and [wave Gary Pam] into cast names."""
    by_lower = {x.lower(): x for x in names}
    for e in events:
        for g in e.get("gestures", []):
            if g["who"] == ["ALL"] or "ALL" in g["who"]:
                g["who"] = list(names)
                continue
            who = []
            for w in g["who"]:
                if w.lower() not in by_lower:
                    raise ValueError(f"Line {g.get('line', '?')}: [{g['name']} {' '.join(g['who'])}] names "
                                     f"'{w}', who isn't in the cast. The cast is: {', '.join(names)}, or ALL.")
                if by_lower[w.lower()] not in who:
                    who.append(by_lower[w.lower()])
            g["who"] = who


def resolve_balloons(events, names):
    """Work out whose balloon each is: "Pam: Hello" is Pam's, and plain words are the speaker's.
    Quotes around the words are dropped; inside them, "Note: this" is never taken for a name."""
    for e in events:
        for b in e.get("balloons", []):
            m = SPEAKERS.fullmatch(b["text"])
            who, unknown = names_in(m.group(1), names) if m else ([], [])
            if who and not unknown:
                b["who"], b["text"] = who, m.group(2)
            elif e["type"] == "line":
                b["who"] = speakers(e)
            else:
                raise ValueError(f"Line {b['line']}: say whose balloon it is, e.g.  [BALLOON {names[0]}: Hello!]"
                                 f"  The cast is: {', '.join(names)}, or ALL.")
            b["text"] = re.sub(r'^(["\u201c])(.*)["\u201d]$', r"\2", b["text"]).strip()
            if not b["text"]:
                raise ValueError(f"Line {b['line']}: [BALLOON] needs some words, e.g. [BALLOON Hello!]")


def parse_script(text):
    """Turn a script into title, set, style, characters and a list of events.

    The format (see Manual.md):
        [SETUP]
        Title = "The Spec"
        Setting = room
        [CHARACTER]
        Name = Pam
        Sex = F
        [SCRIPT]
        Pam: [wave] Hi! [CLOSEUP] Did you read it?
    """
    script = parse_sections(strip_comments(text))
    events, characters = script["events"], script["characters"]
    if not any(e["type"] == "line" for e in events):
        raise ValueError("The script has no dialogue. Write lines like  Bob: Hello.")
    if len(characters) > 4:
        raise ValueError("Talkies handles up to 4 characters.")
    if not characters:
        raise ValueError("The script has no characters.")
    names = [c["name"] for c in characters]
    resolve_looks(events, names)
    fill_targets(events, names)
    resolve_doers(events, names)
    resolve_balloons(events, names)
    out = []  # a cut at the very start of a line is an ordinary shot before it
    for e in events:
        if e["type"] == "line":
            for c in [c for c in e["cuts"] if place(c) == (0, 0)]:
                out.append({"type": "camera", "shot": c["shot"], "target": c["target"]})
            e["cuts"] = [c for c in e["cuts"] if place(c) > (0, 0)]
        out.append(e)
    return {**script, "events": out}


# ---------------------------------------------------------------- audio
def speak(voices, text, voice, rate, out_wav):
    """Make one line's audio; returns float samples in -1..1."""
    samples = voices.speak(text, voice, rate, out_wav, RATE)
    return np.frombuffer(samples.tobytes(), dtype=np.int16).astype(np.float32) / 32768


def speak_line(voices, ev, cast, wav):
    """Speak a line, with everyone in `cast` saying it at once. Each part between [PAUSE]s is spoken on
    its own, with silence between them. Voices differ in speed, so a part lasts as long as its slowest
    voice, and they all start the next part together.
    Returns (audio, tracks, at): tracks has each speaker's (mouth, wide), and at(marker) is a marker's
    time in seconds from the line's start, by the first speaker's voice."""
    text, pauses = ev["text"], ev["pauses"]
    ends = [p["pos"] for p in pauses] + [len(text)]
    parts, pieces, t, begin = [], [], 0.0, 0
    tracks = [([], []) for _ in cast]
    for k, end in enumerate(ends):
        said = text[begin:end]
        words = said.strip() if k == 0 else said.lstrip(" ,.;:!?")  # "Well [PAUSE], fine": no stray comma
        if re.search(r"\w", words) or not pauses:
            takes = [speak(voices, words or "...", c["voice"], c["rate"], wav.replace(".wav", f"_{k}_{i}.wav"))
                     for i, c in enumerate(cast)]
        else:
            takes = [np.zeros(0, np.float32) for _ in cast]
        parts.append({"start": t, "audio": takes[0], "text": said, "pos": begin})
        audio = mix(takes)
        silence = round(pauses[k]["secs"] * RATE) if k < len(pauses) else 0
        pieces += [audio, np.zeros(silence, np.float32)]
        # Mouth values are per frame from the line's start: fill up to where this part begins, then add it.
        first = round(t * FPS)
        for take, (opens, wides) in zip(takes, tracks):
            if len(take):
                mo, mw = mouth_track(take)
                opens[first:] = []
                wides[first:] = []
                opens += [0.0] * (first - len(opens)) + mo
                wides += [0.5] * (first - len(wides)) + mw
        t += (len(audio) + silence) / RATE
        begin = end
    n = max(1, int(np.ceil(t * FPS)))
    for opens, wides in tracks:
        opens += [0.0] * (n - len(opens))
        wides += [0.5] * (n - len(wides))

    def at(marker):
        p = parts[marker["part"]]
        return p["start"] + marker_time(p["audio"], p["text"], marker["pos"] - p["pos"])
    return np.concatenate(pieces), tracks, at


def mix(takes):
    """Several voices at once, a little quieter each so that together they aren't distorted."""
    if len(takes) == 1:
        return takes[0]
    out = np.zeros(max(len(a) for a in takes), np.float32)
    for a in takes:
        out[:len(a)] += a / np.sqrt(len(takes))
    return out / max(1.0, float(np.abs(out).max(initial=0)))


def mouth_track(samples):
    """Per-frame (open, wide) values in 0..1 from loudness and brightness of the sound."""
    hop = RATE // FPS
    n = max(1, int(np.ceil(len(samples) / hop)))
    opens, wides = [], []
    for i in range(n):
        chunk = samples[i * hop:(i + 1) * hop]
        if len(chunk) == 0:
            opens.append(0); wides.append(0.5); continue
        rms = float(np.sqrt(np.mean(chunk ** 2)))
        zc = float(np.mean(np.abs(np.diff(np.sign(chunk))) > 0)) if len(chunk) > 1 else 0
        opens.append(rms)
        wides.append(zc)
    o = np.array(opens)
    peak = np.percentile(o, 95) or 1e-6
    o = np.clip((o / peak - 0.08) / 0.92, 0, 1)
    o = np.convolve(o, [0.25, 0.5, 0.25], mode="same")  # soften flapping
    w = np.array(wides)
    w = np.clip((w - 0.05) / 0.35, 0, 1)
    return [round(float(x), 3) for x in o], [round(float(x), 3) for x in w]


def marker_time(samples, text, pos):
    """Seconds into a spoken line where the text position `pos` falls: estimated from how far
    through the text it is, then moved to the quietest moment nearby (usually a gap between words)."""
    dur = len(samples) / RATE
    if pos <= 0:
        return 0.0
    if pos >= len(text):
        return dur
    est = dur * pos / len(text)
    win, step, reach = int(0.03 * RATE), int(0.01 * RATE), 0.25
    best, best_t = None, est
    t = max(0.0, est - reach)
    while t <= min(dur, est + reach):
        a = int(t * RATE)
        chunk = samples[a:a + win]
        if len(chunk):
            loud = float(np.sqrt(np.mean(chunk ** 2))) * (1 + abs(t - est))  # prefer near the estimate
            if best is None or loud < best:
                best, best_t = loud, t + win / RATE / 2
        t += step / RATE
    return round(min(best_t, dur), 3)


def mark_addressees(timeline):
    """Give a line "to", who the speaker looks at when it starts, if the script shows it. In order:
    [LOOK Name] at the start of the line; an OVER shot beginning with or during the line, which is
    spoken to the person whose shoulder it is; whoever [LOOK] had them looking at in their previous
    line, if they're carrying on; an OVER shot already running. [LOOK]s later in the line are in "looks"."""
    cams = [e for e in timeline if e["type"] == "camera"]
    for L in (e for e in timeline if e["type"] == "line"):
        def over(shots):  # the latest OVER wins
            return next((c["target"] for c in reversed(shots)
                         if c["shot"] == "OVER" and c["target"] and c["target"] not in speakers(L)), None)
        running = [c for c in cams if c["start"] <= L["start"]][-1:]
        fresh = [c for c in running if c["start"] == L["start"]] + \
                [c for c in cams if L["start"] < c["start"] < L["end"]]
        carry = L.pop("carry", None)
        to = L.get("to") or over(fresh) or carry or over(running)
        if to:
            L["to"] = to


def reading_time(text):
    """Seconds a balloon stays up at least, so there's time to read it."""
    return max(1.5, 0.7 + len(text) / 15)


def time_balloons(balloons):
    """Give each balloon its end. It stays until its line ends, or longer if it needs reading time, but
    then it makes way for the next balloon. A character's new balloon always replaces their old one."""
    balloons.sort(key=lambda b: b["start"])
    for i, b in enumerate(balloons):  # two at the same moment, "ALL" then "Pam": Pam gets only her own
        for later in balloons[i + 1:]:
            if later["start"] == b["start"]:
                b["who"] = [w for w in b["who"] if w not in later["who"]]
    balloons = [b for b in balloons if b["who"]]
    for i, b in enumerate(balloons):
        line_end = b.pop("line_end")
        b["end"] = max(line_end, b["start"] + reading_time(b["text"]))
        for later in balloons[i + 1:]:
            if set(later["who"]) & set(b["who"]) or later["start"] >= line_end:
                b["end"] = min(b["end"], later["start"])
        b["end"] = round(b["end"], 3)
    return balloons


def build(script_text, style=None, resolution=None):
    """Make voices and timing for a script. `style` (normal|toon) and `resolution` (width, height)
    override the script's own."""
    plan = parse_script(script_text)
    env_notes = apply_env(plan["env"])
    job = uuid.uuid4().hex[:10]
    jd = os.path.join(JOBS, job)
    os.makedirs(jd)
    chars = {c["name"]: c for c in plan["characters"]}
    voices = tts.Voices()
    for c, v in zip(plan["characters"], voices.assign([c["voice"] for c in plan["characters"]],
                                                      [c.get("sex", "") for c in plan["characters"]])):
        c["voice"] = v
    pieces, t = [np.zeros(int(LEAD_IN * RATE), np.float32)], LEAD_IN
    timeline, actions, balloons = [], [], []  # actions: who starts which gesture when
    for i, ev in enumerate(plan["events"]):
        if ev["type"] == "pause":
            pieces.append(np.zeros(int(ev["secs"] * RATE), np.float32))
            t += ev["secs"]
            timeline.append({**ev, "start": round(t - ev["secs"], 3)})
        elif ev["type"] == "camera":
            timeline.append({**ev, "start": round(t, 3)})
        elif ev["type"] == "action":  # a group gesture or a silent balloon; nobody speaks meanwhile
            shown = ev.get("balloons", [])
            ln = max([GESTURE_LEN.get(g["name"], 0) for g in ev["gestures"]] + [reading_time(b["text"]) for b in shown] + [0])
            balloons += [{"who": b["who"], "text": b["text"], "start": round(t, 3), "line_end": t + ln} for b in shown]
            for g in ev["gestures"]:
                actions += [{"who": w, "name": g["name"], "start": round(t, 3)} for w in g["who"]]
            pieces.append(np.zeros(int((ln + GAP) * RATE), np.float32))
            timeline.append({"type": "action", "start": round(t, 3), "end": round(t + ln, 3)})
            t += ln + GAP
        else:
            audio, tracks, place_time = speak_line(voices, ev, [chars[w] for w in speakers(ev)], os.path.join(jd, f"line{i:03d}.wav"))
            dur = len(audio) / RATE
            for g in ev["gestures"]:
                at = round(t + place_time(g), 3)
                actions += [{"who": w, "name": g["name"], "start": at} for w in g["who"]]
            line = {k: v for k, v in ev.items() if k not in ("cuts", "gestures", "gesture", "looks", "pauses", "with", "balloons")}
            first = [k["to"] for k in ev["looks"] if place(k) == (0, 0)]  # [LOOK Pam] at the start of the line
            if first:
                line["to"] = first[-1]
            line["looks"] = [{"to": k["to"], "start": round(t + place_time(k), 3)}
                             for k in ev["looks"] if place(k) > (0, 0)]
            timeline.append({**line, "start": round(t, 3), "end": round(t + dur, 3), "mouth": tracks[0][0], "wide": tracks[0][1]})
            if ev.get("with"):  # the others speaking this line, each with their own mouth movements
                timeline[-1]["with"] = [{"who": w, "mouth": mo, "wide": mw} for w, (mo, mw) in zip(ev["with"], tracks[1:])]
            balloons += [{"who": b["who"], "text": b["text"], "start": round(t + place_time(b), 3), "line_end": t + dur}
                         for b in ev["balloons"]]
            for c in ev["cuts"]:  # camera changes partway through the line
                timeline.append({"type": "camera", "shot": c["shot"], "target": c["target"],
                                 "other": next((w for w in speakers(ev) if w != c["target"]), None),
                                 "start": round(t + place_time(c), 3)})
            pieces.append(audio)
            pieces.append(np.zeros(int(GAP * RATE), np.float32))
            t += dur + GAP
    pieces.append(np.zeros(int(TAIL * RATE), np.float32))
    mark_addressees(timeline)
    full = np.concatenate(pieces)
    with wave.open(os.path.join(jd, "full.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
        w.writeframes((np.clip(full, -1, 1) * 32767).astype(np.int16).tobytes())
    duration = len(full) / RATE
    width, height = resolution or plan["resolution"] or DEFAULT_SIZE
    result = {"job": job, "fps": FPS, "duration": round(duration, 3), "width": width, "height": height,
              "frames": int(np.ceil(duration * FPS)), "audio": f"/jobs/{job}/full.wav",
              "title": plan["title"], "set": plan["set"], "style": style or plan["style"],
              "characters": plan["characters"],
              "timeline": timeline, "actions": sorted(actions, key=lambda a: a["start"]),
              "balloons": time_balloons(balloons), "gesture_len": GESTURE_LEN, "warnings": plan["notes"] + env_notes + voices.warnings}
    with open(os.path.join(jd, "plan.json"), "w") as f:
        json.dump(result, f)
    return result


def movie_path(title):
    """Where a movie with this title is saved unless told otherwise: movies/The_Spec.mp4"""
    safe = re.sub(r"[^\w\- ]", "", title).strip().replace(" ", "_") or "movie"
    return os.path.join(MOVIES, safe + ".mp4")


def finish(job, frames, out=None):
    """Join a job's frames and sound into an MP4, replacing any file already there
    (whoever starts the job asks about that first)."""
    jd = os.path.join(JOBS, job)
    with open(os.path.join(jd, "plan.json")) as f:
        plan = json.load(f)
    os.makedirs(MOVIES, exist_ok=True)
    out = out or movie_path(plan["title"])
    new = os.path.splitext(out)[0] + ".new.mp4"  # the old movie stays until the new one is complete
    cmd = [FFMPEG, "-y", "-loglevel", "error", "-framerate", str(FPS),
           "-i", os.path.join(jd, "f%05d.jpg"), "-i", os.path.join(jd, "full.wav"),
           "-frames:v", str(frames),
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "medium",
           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest", new]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        if os.path.exists(new):
            os.unlink(new)
        raise ValueError("ffmpeg failed: " + r.stderr[-500:])
    try:
        os.replace(new, out)
    except OSError as e:  # e.g. on Windows, the old movie is open in a player
        raise ValueError(f"couldn't replace {out} ({e.strerror}). The new movie is saved as {new}")
    for name in os.listdir(jd):  # frames are no longer needed
        if name.endswith(".jpg"):
            os.unlink(os.path.join(jd, name))
    return out


def list_voices():
    return [{"name": v} for v in tts.Voices().installed]


# ---------------------------------------------------------------- web
class Server(ThreadingHTTPServer):
    # How many connections may wait their turn. The page sends several frames at once, and Python's
    # usual 5 isn't enough on a busy computer: the rest are refused, which would stop the movie.
    request_queue_size = 64


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=WEB, **kw)

    quiet = False  # the command-line tool turns request logging off

    def log_message(self, fmt, *args):
        if not self.quiet and "/api/frame" not in (str(args[0]) if args else ""):
            sys.stderr.write("%s\n" % (fmt % args))

    def send_json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def translate_path(self, path):
        p = urlparse(path).path
        if p.startswith("/jobs/") or p.startswith("/movies/"):
            base = JOBS if p.startswith("/jobs/") else MOVIES
            rel = os.path.normpath(p.split("/", 2)[2])
            if rel.startswith(".."):
                return os.path.join(WEB, "404")
            return os.path.join(base, rel)
        return super().translate_path(path)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/api/exists":  # would saving this title replace a movie?
            path = movie_path(parse_qs(u.query).get("title", [""])[0])
            return self.send_json({"exists": os.path.exists(path), "name": os.path.basename(path)})
        if u.path == "/api/voices":
            return self.send_json(list_voices())
        return super().do_GET()

    def do_POST(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        try:
            if u.path == "/api/build":
                return self.send_json(build(json.loads(body)["script"]))
            if u.path == "/api/frame":
                job, n = q["job"][0], int(q["n"][0])
                if not re.fullmatch(r"[0-9a-f]{10}", job):
                    raise ValueError("bad job")
                with open(os.path.join(JOBS, job, f"f{n:05d}.jpg"), "wb") as f:
                    f.write(body)
                if HOOKS.get("frame"):
                    HOOKS["frame"](n)
                return self.send_json({"ok": True})
            if u.path == "/api/finish":
                job = q["job"][0]
                if not re.fullmatch(r"[0-9a-f]{10}", job):
                    raise ValueError("bad job")
                out = finish(job, int(q["frames"][0]), HOOKS.get("out"))
                if HOOKS.get("done"):
                    HOOKS["done"](out)
                return self.send_json({"url": "/movies/" + os.path.basename(out), "path": out})
            if u.path == "/api/error":
                if HOOKS.get("error"):
                    HOOKS["error"](body.decode(errors="replace"))
                return self.send_json({"ok": True})
            self.send_json({"error": "not found"}, 404)
        except ConnectionError:
            pass  # the page went away before it got its answer; it sends a frame again if it needs to
        except ValueError as e:
            if HOOKS.get("error"):
                HOOKS["error"](str(e))
            self.send_json({"error": str(e)}, 400)
        except Exception as e:  # keep the server alive, show the problem
            if HOOKS.get("error"):
                HOOKS["error"](f"{type(e).__name__}: {e}")
            self.send_json({"error": f"{type(e).__name__}: {e}"}, 500)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8765))
    os.makedirs(JOBS, exist_ok=True)
    print(f"Talkies running at http://localhost:{port}")
    Server(("127.0.0.1", port), Handler).serve_forever()
