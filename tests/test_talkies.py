# Copyright (c) 2026 Geoffrey Horton
# SPDX-License-Identifier: MIT
"""Automatic tests. Run them all from the Talkies folder with:

    python3 -m unittest discover tests

They use a pretend voice, so they give the same answers on every computer. The last one
makes a real movie, and is skipped if there's no browser or ffmpeg.
"""
import contextlib
import io
import os
import shutil
import struct
import sys
import tempfile
import unittest
import wave
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import server  # noqa: E402
import talkies  # noqa: E402
import tts  # noqa: E402

CAST = "[CHARACTER]\nName = Al\nSex = M\n[CHARACTER]\nName = Bea\nSex = F\n[CHARACTER]\nName = Walt\nSex = M\n"
HEAD = "[SETUP]\n" + CAST + "[SCRIPT]\n"
FIRST = HEAD.count("\n") + 1  # line number of the first line after HEAD


class FakeEngine:
    """A voice that hums for a tenth of a second per letter."""
    name = "say"
    said = []

    def voices(self):
        return ["Daniel", "Samantha", "Rishi", "Karen"]

    def speak(self, text, voice, wpm, out):
        self.said.append(text)
        with wave.open(out, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(48000)
            w.writeframes((struct.pack("<h", 8000) * 100 + struct.pack("<h", -8000) * 100) * (24 * len(text)))


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        FakeEngine.said = []
        for p in (mock.patch.object(tts, "pick_engine", FakeEngine), mock.patch.object(server, "JOBS", self.dir),
                  mock.patch.dict(os.environ)):
            p.start()
            self.addCleanup(p.stop)

    def build(self, script, **kw):
        plan = server.build(HEAD + script, **kw)
        self.lines = [e for e in plan["timeline"] if e["type"] == "line"]
        self.cams = [e for e in plan["timeline"] if e["type"] == "camera"]
        return plan

    def fails(self, script, *parts):
        """The script is refused, and the message contains each of `parts`."""
        with self.assertRaises(ValueError) as e:
            server.parse_script(script)
        for p in parts:
            self.assertIn(p, str(e.exception))


class Parsing(Case):
    def test_examples_parse(self):
        folder = os.path.join(ROOT, "examples")
        for f in os.listdir(folder):
            with open(os.path.join(folder, f), encoding="utf-8") as h:
                self.assertTrue(server.parse_script(h.read())["events"], f)

    def test_setup_and_characters(self):
        p = server.parse_script('[SETUP]\nTitle = "My Movie"  # note\nSetting = Computer Lab\nStyle = cartoon\n'
                                'Resolution = 641x360\n[Character]\nname = Al\nSkin = tan\nHat = top hat\nOutfit = robe\n'
                                'OutfitColor = 0x38d\nHair = none\nSpeed = 200\n[SCRIPT]\nal: Hi.\n')
        self.assertEqual((p["title"], p["set"], p["style"], p["resolution"]), ("My Movie", "lab", "toon", (640, 360)))
        c = p["characters"][0]
        self.assertEqual((c["hat"], c["outfit"], c["color"], c["hair"], c["rate"]), ("top", "robes", "#3388dd", "none", 200))
        self.assertEqual(p["events"][0]["who"], "Al")

    def test_comments(self):
        p = server.parse_script(HEAD + "/* not\nthis */\nAl: One. // two\nAl: Number \\#1 # three\n")
        self.assertEqual([e["text"] for e in p["events"]], ["One.", "Number #1"])

    def test_stage_directions_are_not_spoken(self):
        e = server.parse_script(HEAD + "Al: Oh (sighs) well, (wave) hi.\n")["events"][0]
        self.assertEqual(e["text"], "Oh well, hi.")
        self.assertEqual([g["name"] for g in e["gestures"]], ["wave"])

    def test_gestures_for_others(self):
        p = server.parse_script(HEAD + "Al: Hi [Thumbs Up Bea and walt] there.\n[bow ALL]\n")
        self.assertEqual(p["events"][0]["gestures"][0]["who"], ["Bea", "Walt"])
        self.assertEqual(p["events"][1]["gestures"][0]["who"], ["Al", "Bea", "Walt"])

    def test_mistakes_name_the_line(self):
        n = f"Line {FIRST}:"
        for script, *parts in [
            ("Al: [dance] Hi.", n, "'[dance]'", "laugh", "LOOK"),
            ("Zed: Hi.", n, "Zed has no [CHARACTER]"),
            ("What?", n, "I don't understand"),
            ("[bow]", n, "say who does it"),
            ("[wave Zed]\nAl: Hi.", n, "'Zed'", "isn't in the cast"),
            ("[ZOOM]", n, "unknown camera"),
            ("Al: [wave]", n, "nothing to say"),
            ("[PAUSE soon]", n, "number of seconds"),
            ("Al: Hi [PAUSE soon].", n, "number of seconds"),
            ("Al: [LOOK Zed] Hi.", n, "isn't in the cast"),
            ("Al: [LOOK] Hi.", n, "needs a name"),
            ("Al: [LOOK Al] Hi.", n, "can't look at"),
            ("[LOOK Al]", n, "inside the speaker's line"),
            ("[CLOSEUP Zed]\nAl: Hi.", "isn't in the cast"),
            ("[WIDE]", "no dialogue"),
        ]:
            with self.subTest(script):
                self.fails(HEAD + script + "\n", *parts)

    def test_old_blender_setting_is_only_a_note(self):
        p = server.parse_script('[SETUP]\nTALKIES_BLENDER = "E:\\Blender\\blender.exe"\n' + CAST + "[SCRIPT]\nAl: Hi.\n")
        self.assertIn("Line 2", p["notes"][0])
        self.assertEqual(p["env"], {})

    def test_speaking_together(self):
        def who(names):
            return server.speakers(server.parse_script(HEAD + names + ": Hi.\n")["events"][0])
        self.assertEqual(who("Al"), ["Al"])
        for names in ("Al and Walt", "al, walt", "Al Walt", "Al & Walt", "Al, and Walt", "Al, Walt, Al"):
            self.assertEqual(who(names), ["Al", "Walt"], names)
        self.assertEqual(who("Walt, Al, and Bea"), ["Walt", "Al", "Bea"])
        self.assertEqual(who("everyone"), ["Al", "Bea", "Walt"])
        e = server.parse_script(HEAD + "Al and Bea: [wave] Hi.\n")["events"][0]
        self.assertEqual(e["gestures"][0]["who"], ["Al", "Bea"])
        self.fails(HEAD + "Al and Zed: Hi.\n", f"Line {FIRST}:", "Zed has no")
        self.fails(HEAD + "Al and Bea: [LOOK Bea] Hi.\n", "can't look at")
        self.fails(HEAD + "Al and Bea: [wave]\n", "Al and Bea have nothing to say")

    def test_balloon_owners(self):
        def balloon(line):
            b, = server.parse_script(HEAD + line + "\nAl: Bye.\n")["events"][0]["balloons"]
            return b["who"], b["text"]
        self.assertEqual(balloon("Al: [balloon Quasar (big)!] Kway-sar!"), (["Al"], "Quasar (big)!"))
        self.assertEqual(balloon("Al: [BALLOON Note: this] Hi."), (["Al"], "Note: this"))
        self.assertEqual(balloon("Al: [BALLOON bea: Zzz] Hi."), (["Bea"], "Zzz"))
        self.assertEqual(balloon('Al: [BALLOON "Bea: hello"] Hi.'), (["Al"], "Bea: hello"))
        self.assertEqual(balloon("Al and Bea: [BALLOON Wave!] Hi."), (["Al", "Bea"], "Wave!"))
        self.assertEqual(balloon('[BALLOON Al, Walt: "Hm."]'), (["Al", "Walt"], "Hm."))
        self.fails(HEAD + "Al: [BALLOON] Hi.\n", f"Line {FIRST}:", "needs some words")
        self.fails(HEAD + "[BALLOON Hello]\nAl: Hi.\n", f"Line {FIRST}:", "whose balloon")
        self.fails(HEAD + "Al: [BALLOON Hello]\n", "nothing to say", "[BALLOON Al: Hello!]")

    def test_bad_settings(self):
        end = "\n[SCRIPT]\nAl: Hi.\n"
        for script, *parts in [
            ("", "empty"),
            ("Al: Hi.\n", "Line 1", "[SETUP]"),
            ("[SETUP]\nColour = red\n" + CAST, "Line 2", "no setting 'Colour'"),
            ("[SETUP]\nSetting = moon\n" + CAST, "moon", "park"),
            ("[SETUP]\nStyle = oil\n" + CAST, "oil", "toon"),
            ("[SETUP]\nResolution = big\n" + CAST, "Line 2", "Resolution"),
            ("[SETUP]\n[CHARACTER]\nName = Al\nHat = fez", "Line 4", "Hat"),
            ("[SETUP]\n[CHARACTER]\nName = Al\nOutfitColor = #ff0000", "Line 4", "0xff0000"),
            ("[SETUP]\n[CHARACTER]\nName = Al\nSkin = plaid", "Line 4", "skin color"),
            ("[SETUP]\n[CHARACTER]\nName = Al\nSpeed = 900", "Line 4", "out of range"),
            ("[SETUP]\n[CHARACTER]\nSex = M", "Line 2", "no Name"),
            ("[SETUP]\n" + CAST + "[CHARACTER]\nName = al", "two characters"),
            ("[SETUP]\n" + CAST + "[CHARACTER]\nName = C\n[CHARACTER]\nName = D", "up to 4"),
        ]:
            with self.subTest(script[:60]):
                self.fails(script + end if script else "", *parts)


class Timing(Case):
    def test_a_plain_movie(self):
        plan = self.build("Al: Hello.\nBea: Hi.\n")
        a, b = self.lines
        self.assertAlmostEqual(a["start"], server.LEAD_IN, 3)
        self.assertAlmostEqual(a["end"] - a["start"], 0.6, 3)  # six letters
        self.assertAlmostEqual(b["start"], a["end"] + server.GAP, 3)
        self.assertAlmostEqual(plan["duration"], b["end"] + server.GAP + server.TAIL, 3)
        self.assertEqual(plan["frames"], round(plan["duration"] * server.FPS + 0.49))
        self.assertGreater(max(a["mouth"]), 0.5)

    def test_pause_between_lines(self):
        self.build("Al: Hello.\n[PAUSE 2.5]\nBea: Hi.\n")
        self.assertAlmostEqual(self.lines[1]["start"] - self.lines[0]["end"], 2.5 + server.GAP, 3)

    def test_pause_inside_a_line(self):
        plan = self.build("Al: Well, [nod] [PAUSE 2] [CLOSEUP] [LOOK Walt] I see.\n")
        line, = self.lines
        self.assertEqual(FakeEngine.said, ["Well,", "I see."])
        self.assertEqual(line["text"], "Well, I see.")
        self.assertAlmostEqual(line["end"] - line["start"], 0.5 + 2 + 0.6, 3)
        self.assertAlmostEqual(plan["actions"][0]["start"], line["start"] + 0.5, 2)       # before the pause
        self.assertAlmostEqual(self.cams[0]["start"], line["start"] + 2.5, 2)             # after it
        self.assertAlmostEqual(line["looks"][0]["start"], line["start"] + 2.5, 2)
        during = line["mouth"][14:58]
        self.assertEqual(max(during), 0)

    def test_together_restarts_after_a_pause(self):
        real = FakeEngine.speak

        def speak(engine, text, voice, wpm, out):  # Bea talks at half the speed
            real(engine, text * (2 if voice == "Samantha" else 1), voice, wpm, out)
        with mock.patch.object(FakeEngine, "speak", speak):
            self.build("Al and Bea: Hello. [PAUSE 1] Bye.\nWalt: Hi.\n")
        line = self.lines[0]
        bea, = line["with"]
        self.assertAlmostEqual(line["end"] - line["start"], 1.2 + 1 + 0.8, 3)  # as long as the slower voice
        self.assertAlmostEqual(len(line["mouth"]), len(bea["mouth"]), delta=1)
        self.assertLess(max(line["mouth"][16:52]), 0.1)      # Al finishes first and waits
        self.assertGreater(min(bea["mouth"][16:26]), 0.1)
        self.assertGreater(min(line["mouth"][54:60] + bea["mouth"][54:60]), 0.1)  # both start again together

    def test_balloon_times(self):
        def times(script):
            return [(b["who"], b["text"], b["start"], b["end"]) for b in self.build(script)["balloons"]]
        long = "I have a great deal to say"
        (_, _, a, b), = times(f"Al: [BALLOON Hi] {long}.\n")
        self.assertEqual((a, b), (self.lines[0]["start"], self.lines[0]["end"]))
        (_, _, a, b), = times("Al: [BALLOON Hi] Yo.\nBea: What?\n")  # a short line leaves reading time
        self.assertAlmostEqual(b - a, 1.5, 3)
        one, two = times("Al: [BALLOON Hi] Yo.\nBea: [BALLOON Oh] What?\n")  # but makes way for the next
        self.assertEqual(one[3], two[2])
        one, two = times(f"Al: [BALLOON One] {long}, [BALLOON Two] {long}.\n")
        self.assertEqual(one[3], two[2])
        both = times("ALL: [BALLOON Bye!] [BALLOON Bea: Hmph] Goodbye.\n")
        self.assertEqual([b[:2] for b in both], [(["Al", "Walt"], "Bye!"), (["Bea"], "Hmph")])

    def test_silent_balloon_holds_the_movie(self):
        b, = self.build("Al: Hi.\n[BALLOON Bea: Hmm]\nAl: Well?\n")["balloons"]
        self.assertAlmostEqual(b["end"] - b["start"], 1.5, 3)
        self.assertGreater(self.lines[1]["start"], b["end"])

    def test_everyone_waits_for_a_group_gesture(self):
        plan = self.build("Al: Hi.\n[bow ALL]\nBea: Hi.\n")
        self.assertEqual(sorted(a["who"] for a in plan["actions"]), ["Al", "Bea", "Walt"])
        self.assertAlmostEqual(self.lines[1]["start"] - self.lines[0]["end"],
                               server.GESTURE_LEN["bow"] + 2 * server.GAP, 3)

    def test_overrides(self):
        plan = self.build("Al: Hi.\n", style="toon", resolution=(320, 240))
        self.assertEqual((plan["style"], plan["width"], plan["height"]), ("toon", 320, 240))


class Looking(Case):
    def to(self, script):
        self.build(script)
        return [e.get("to") for e in self.lines]

    def test_look(self):
        self.assertEqual(self.to("Al: Hi.\nBea: [LOOK Walt] Really? [look at al] Well.\nBea: More.\nWalt: No.\n"),
                         [None, "Walt", "Al", None])
        self.assertEqual([k["to"] for k in self.lines[1]["looks"]], ["Al"])

    def test_over_shows_who_is_addressed(self):
        self.assertEqual(self.to("Al: Hi.\nWalt: Hi.\n[OVER Al]\nBea: Yes.\n"), [None, None, "Al"])

    def test_look_beats_over(self):
        self.assertEqual(self.to("Bea: [OVER Al] [LOOK Walt] Hi.\nBea: Still him.\nBea: [OVER Al] Now you.\n"),
                         ["Walt", "Walt", "Al"])

    def test_together(self):
        self.assertEqual(self.to("Al: Hi.\nBea and Walt: [LOOK Al] Hi.\nWalt: And you?\nAl: Fine.\n"),
                         [None, "Al", "Al", None])
        self.build("Al: Hi.\nBea and Walt: [OVER] No.\nAl: [OVER] Oh.\n")
        self.assertEqual([(c["shot"], c["target"]) for c in self.cams], [("OVER", "Al"), ("OVER", "Bea")])

    def test_shots_without_names(self):
        self.build("[CLOSEUP]\nAl: Hi.\nBea: [LOOK Walt] [OVER] Hi. [CLOSEUP] Well.\n[OVER]\nWalt: Hi.\n")
        self.assertEqual([(c["shot"], c["target"]) for c in self.cams],
                         [("CLOSE", "Al"), ("OVER", "Walt"), ("CLOSE", "Bea"), ("OVER", "Bea")])


class Voices(Case):
    def test_choosing(self):
        v = tts.Voices()
        self.assertEqual(v.assign(["karen", "Nobody, Rishi", None, None], ["", "", "f", "m"]),
                         ["Karen", "Rishi", "Samantha", "Daniel"])
        self.assertEqual(v.warnings, [])

    def test_missing_voice_is_replaced(self):
        v = tts.Voices()
        self.assertEqual(v.assign(["Nobody"], ["f"]), ["Samantha"])
        self.assertIn("Nobody", v.warnings[0])


class CommandLine(Case):
    def test_overwrite_question(self):
        path = os.path.join(self.dir, "m.mp4")
        talkies.check_overwrite(path)  # nothing there: no question
        open(path, "w").close()
        for answer, ok in (("y", True), ("YES", True), ("", False), ("n", False)):
            with self.subTest(answer), mock.patch("builtins.input", return_value=answer), \
                    mock.patch.object(sys, "stdin", mock.Mock(isatty=lambda: True)), \
                    contextlib.redirect_stderr(io.StringIO()):
                if ok:
                    talkies.check_overwrite(path)
                else:
                    self.assertRaises(SystemExit, talkies.check_overwrite, path)

    def test_movie_names(self):
        self.assertEqual(os.path.basename(server.movie_path("Hello: World!")), "Hello_World.mp4")
        self.assertEqual(os.path.basename(server.movie_path("???")), "movie.mp4")

    @unittest.skipUnless(talkies.find_browser() and tts.ffmpeg_path(), "needs a browser and ffmpeg")
    def test_make_a_movie(self):
        script, movie = os.path.join(self.dir, "s.txt"), os.path.join(self.dir, "m.mp4")
        with open(script, "w") as f:
            f.write(HEAD + "Al and Bea: [BALLOON Hello!] Hi.\n")
        argv = ["talkies.py", script, "--resolution", "240p", "-o", movie]
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stderr(io.StringIO()), \
                contextlib.redirect_stdout(io.StringIO()):
            talkies.main()
        self.assertGreater(os.path.getsize(movie), 5000)


if __name__ == "__main__":
    unittest.main()
