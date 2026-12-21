# Copyright (c) 2026 Geoffrey Horton
# SPDX-License-Identifier: MIT
"""Text to speech on macOS, Windows and Linux.

Engines (picked automatically, or set TALKIES_TTS=say|sapi|espeak):
  say     macOS built-in voices                  (e.g. Daniel, Samantha)
  sapi    Windows built-in voices, via PowerShell (e.g. Microsoft David Desktop)
  espeak  Linux espeak-ng / espeak               (e.g. en-us+m3, en-gb+f2)
  piper   any OS: a voice given as a path to a Piper .onnx model file
          (needs the `piper` program; set TALKIES_PIPER if it isn't on PATH)

A voice a script asks for that this computer doesn't have is swapped for a
default voice, with a warning, so scripts written on one system still work on
another. Every result is converted to 16-bit mono WAV at the requested rate.
"""
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from array import array

IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"

# Preferred defaults, clearest first; only installed ones are used.
PREFERRED = {
    "say": ["Daniel", "Samantha", "Rishi", "Karen", "Moira", "Tessa"],
    "sapi": ["Microsoft David Desktop", "Microsoft Zira Desktop", "Microsoft Mark",
             "Microsoft Hazel Desktop", "Microsoft George", "Microsoft Susan"],
    "espeak": ["en-us+m3", "en-us+f3", "en-gb+m4", "en-gb+f2", "en-us+m7", "en-gb+f4"],
}
# Which voices are male and which female, by first name (macOS, Windows and common Piper models).
MALE = {"daniel", "rishi", "aaron", "arthur", "evan", "nathan", "tom", "alex", "fred", "ralph", "albert",
        "reed", "rocko", "eddy", "grandpa", "gordon", "lee", "oliver", "junior", "aman", "david", "mark",
        "george", "richard", "james", "sean", "ravi", "guy", "ryan", "joe", "john", "alan", "bryce",
        "danny", "kusal", "lessac_m", "norman", "jamie"}
FEMALE = {"samantha", "karen", "moira", "tessa", "fiona", "victoria", "kathy", "flo", "grandma", "sandy",
          "shelley", "allison", "ava", "susan", "serena", "kate", "veena", "zoe", "nicky", "joelle",
          "catherine", "zira", "hazel", "heera", "linda", "eva", "jenny", "aria", "amy", "kristin",
          "lessac", "libritts", "jenny_dioco", "southern_english_female", "alba", "cori", "kathleen"}
SAY_WPM = 175  # rough speaking speeds at each engine's default setting
SAPI_WPM = 180


def ffmpeg_path():
    return shutil.which("ffmpeg") or next(
        (p for p in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg") if os.path.exists(p)), None)


def _run(cmd, **kw):
    kw.setdefault("capture_output", True)
    kw.setdefault("text", True)
    if IS_WIN:
        kw.setdefault("creationflags", 0x08000000)  # CREATE_NO_WINDOW
    return subprocess.run(cmd, **kw)


def _temp_text(text):
    f = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8")
    f.write(text)
    f.close()
    return f.name


# ------------------------------------------------------------------ engines
class Say:
    name = "say"

    def voices(self):
        r = _run(["say", "-v", "?"])
        out = []
        for row in r.stdout.splitlines():
            m = re.match(r"(.+?)\s+([a-z]{2}_[A-Z]{2})\s+#", row)
            if m and m.group(2).startswith("en_"):
                out.append(m.group(1).strip())
        return out

    def speak(self, text, voice, wpm, out):
        txt = _temp_text(text)
        try:
            cmd = ["say", "-v", voice, "-f", txt, "-o", out, "--file-format=WAVE", "--data-format=LEI16@48000"]
            if wpm:
                cmd += ["-r", str(wpm)]
            r = _run(cmd)
        finally:
            os.unlink(txt)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip())


_PS_SPEAK = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SelectVoice($env:TALKIES_VOICE)
$s.Rate = [int]$env:TALKIES_RATE
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(48000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$s.SetOutputToWaveFile($env:TALKIES_OUT, $fmt)
$s.Speak([IO.File]::ReadAllText($env:TALKIES_TEXT, [Text.Encoding]::UTF8))
$s.Dispose()
"""
_PS_LIST = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.GetInstalledVoices() | Where-Object { $_.Enabled } | ForEach-Object { $_.VoiceInfo.Name + '|' + $_.VoiceInfo.Culture.Name }
"""


class Sapi:
    name = "sapi"

    def _ps(self):
        return shutil.which("powershell") or shutil.which("pwsh") or "powershell"

    def voices(self):
        r = _run([self._ps(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", _PS_LIST])
        out = []
        for row in r.stdout.splitlines():
            if "|" in row:
                name, culture = row.rsplit("|", 1)
                if culture.lower().startswith("en"):
                    out.append(name.strip())
        return out

    def speak(self, text, voice, wpm, out):
        rate = 0 if not wpm else max(-10, min(10, round((wpm - SAPI_WPM) / 12)))
        txt = _temp_text(text)
        env = dict(os.environ, TALKIES_VOICE=voice, TALKIES_RATE=str(rate), TALKIES_OUT=out, TALKIES_TEXT=txt)
        try:
            r = _run([self._ps(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", _PS_SPEAK], env=env)
        finally:
            os.unlink(txt)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip() or r.stdout.strip())


class Espeak:
    name = "espeak"

    def _exe(self):
        return shutil.which("espeak-ng") or shutil.which("espeak")

    def voices(self):
        r = _run([self._exe(), "--voices=en"])
        langs = set()
        for row in r.stdout.splitlines()[1:]:
            cols = row.split()
            if len(cols) >= 2:
                langs.add(cols[1].lower())
        # voice variants (+m1..m7, +f1..f5) work with any language
        return sorted(langs) + [v for v in PREFERRED["espeak"] if v.split("+")[0] in langs]

    def speak(self, text, voice, wpm, out):
        txt = _temp_text(text)
        try:
            r = _run([self._exe(), "-v", voice, "-s", str(wpm or 165), "-w", out, "-f", txt])
        finally:
            os.unlink(txt)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip())


class Piper:
    name = "piper"

    def exe(self):
        return os.environ.get("TALKIES_PIPER") or shutil.which("piper")

    def speak(self, text, model, wpm, out):
        if not self.exe():
            raise RuntimeError("the voice is a Piper model, but the `piper` program wasn't found "
                               "(install it, or set TALKIES_PIPER to its path)")
        cmd = [self.exe(), "--model", model, "--output_file", out]
        if wpm:
            cmd += ["--length_scale", f"{165 / float(wpm):.3f}"]
        r = _run(cmd, input=text)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip()[-400:])


def pick_engine():
    want = os.environ.get("TALKIES_TTS", "").lower()
    engines = {"say": Say, "sapi": Sapi, "espeak": Espeak}
    if want in engines:
        return engines[want]()
    if IS_MAC:
        return Say()
    if IS_WIN:
        return Sapi()
    if Espeak()._exe():
        return Espeak()
    return None


# ------------------------------------------------------------------ public API
class Voices:
    """Chooses and makes voices for one movie."""

    def __init__(self):
        self.engine = pick_engine()
        self.installed = list(dict.fromkeys(self.engine.voices())) if self.engine else []
        pref = [v for v in PREFERRED.get(getattr(self.engine, "name", ""), []) if self.find(v)]
        self.defaults = [self.find(v) for v in pref] + [v for v in self.installed if v not in pref]
        self.warnings = []

    def find(self, name):
        """Installed voice matching name exactly, ignoring case, or as a unique part of a name."""
        if not name:
            return None
        low = name.lower()
        exact = [v for v in self.installed if v.lower() == low]
        if exact:
            return exact[0]
        # macOS lists e.g. "Samantha (English (US))"; Windows "Microsoft Zira Desktop"
        part = [v for v in self.installed if low in v.lower()]
        return part[0] if part else None

    @staticmethod
    def sex_of(voice):
        """'m', 'f' or '' (unknown) for a voice name."""
        low = os.path.basename(voice).lower()
        m = re.search(r"\+([mf])\d*$", low)  # espeak variants like en-us+f3
        if m:
            return m.group(1)
        low = low.replace("microsoft ", "")
        if low.startswith("en_") or low.startswith("en-"):  # Piper: en_US-amy-medium.onnx
            low = re.split(r"[-_]", low, 2)[-1] if low.count("-") else low
        first = re.split(r"[\s(\-.]", low)[0]
        return "m" if first in MALE else "f" if first in FEMALE else ""

    def first_found(self, req):
        """The first voice in a comma-separated list ("Daniel, David, en-gb+m4") that this
        computer has: an installed voice, or a Piper model file that exists. None if none is."""
        for alt in [a.strip() for a in (req or "").split(",") if a.strip()]:
            if alt.lower().endswith(".onnx"):
                if os.path.exists(alt):
                    return alt
            elif self.find(alt):
                return self.find(alt)
        return None

    def assign(self, requests, sexes=None):
        """Pick a voice for each character; `requests` is the voice each asked for (or None),
        `sexes` the sex of each character ('m', 'f' or '').

        A request may list alternatives separated by commas; the first this computer has is
        used. The rest get default voices of the right sex where known, avoiding ones another
        character already uses where possible.
        """
        sexes = sexes or [""] * len(requests)
        chosen = [self.first_found(req) for req in requests]
        pool = self.defaults
        if not pool and Piper().exe():
            pool = sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "voices", "*.onnx")))
        for i, req in enumerate(requests):
            if chosen[i]:
                continue
            if not pool:
                raise ValueError(no_voice_help())
            free = [v for v in pool if v not in chosen] or pool
            if sexes[i]:
                same = [v for v in free if self.sex_of(v) == sexes[i]] or \
                       [v for v in pool if self.sex_of(v) == sexes[i]]
                free = same or free
            chosen[i] = free[0]
            if req and req.strip(", "):
                if "," in req.strip(", "):
                    self.warnings.append(f'None of the voices "{req.strip(", ")}" is on this computer; '
                                         f'using "{chosen[i]}" instead.')
                else:
                    self.warnings.append(f'Voice "{req.strip(", ")}" isn\'t on this computer; using "{chosen[i]}" instead.')
        return chosen

    def speak(self, text, voice, wpm, out_wav, rate=48000):
        """Make out_wav (16-bit mono at `rate`) and return its samples as an array of ints."""
        raw = out_wav + ".raw.wav"
        engine = Piper() if voice.lower().endswith(".onnx") else self.engine
        try:
            engine.speak(text, voice, wpm, raw)
        except RuntimeError as e:
            raise ValueError(f'The voice "{voice}" didn\'t work: {e or "unknown error"}')
        if not os.path.exists(raw):
            raise ValueError(f'The voice "{voice}" made no sound file.')
        if not _is_format(raw, rate):
            ff = ffmpeg_path()
            if not ff:
                raise ValueError("ffmpeg is needed to convert the voice audio, but it wasn't found.")
            r = _run([ff, "-y", "-loglevel", "error", "-i", raw, "-ac", "1", "-ar", str(rate),
                      "-sample_fmt", "s16", out_wav])
            if r.returncode != 0:
                raise ValueError("ffmpeg couldn't convert the voice audio: " + r.stderr[-300:])
            os.unlink(raw)
        else:
            os.replace(raw, out_wav)
        return read_wav(out_wav)


def _is_format(path, rate):
    try:
        with wave.open(path) as w:
            return w.getnchannels() == 1 and w.getsampwidth() == 2 and w.getframerate() == rate
    except (wave.Error, EOFError):
        return False


def read_wav(path):
    with wave.open(path) as w:
        data = array("h")
        data.frombytes(w.readframes(w.getnframes()))
    if sys.byteorder == "big":
        data.byteswap()
    return data


def write_wav(path, samples, rate):
    data = array("h", samples)
    if sys.byteorder == "big":
        data.byteswap()
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(data.tobytes())


def no_voice_help():
    if IS_MAC:
        return "No English voices found by `say`."
    if IS_WIN:
        return "No English voices found. Add one in Settings > Time & language > Speech."
    return ("No speech engine found. Install espeak-ng (e.g. `sudo apt install espeak-ng`), "
            "or install Piper and put .onnx voice models in the voices/ folder.")


def describe():
    """Text for `talkies.py --voices`."""
    v = Voices.__new__(Voices)
    try:
        Voices.__init__(v)
    except Exception as e:  # engine broken
        return f"Speech engine problem: {e}"
    if not v.engine:
        return no_voice_help()
    lines = [f"Speech engine: {v.engine.name}", "Default voices, in the order characters get them:"]
    lines += [f"  {x}" for x in v.defaults[:6]]
    lines += ["All English voices:"] + [f"  {x}" for x in v.installed]
    if Piper().exe():
        lines.append("Piper is installed: use voice=path/to/model.onnx, or put models in voices/.")
    return "\n".join(lines)
