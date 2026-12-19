# Talkies

Type a screenplay, get a cartoon MP4. Characters speak with your computer's voices, their mouths move with the sound, they gesture on cue, and the camera cuts where you say. Two looks: smooth 3D, or a flat cartoon style with ink outlines (`Style = toon`). Works on macOS, Windows and Linux.

```bash
python3 talkies.py examples/the_spec.txt --open
```

**See [Manual.md](Manual.md)** for setup on each system, the full script language, voices and all options.

A script looks like this:

```
[SETUP]
Title = "The Spec"
Setting = room

[CHARACTER]
Name = Gary
Sex = M
Hat = cap

[CHARACTER]
Name = Pam
Sex = F
Outfit = robes

[SCRIPT]
[WIDE]
Gary: [wave] Morning, Pam. [CLOSEUP Pam] Did you read the spec?
Pam: [nod] All forty pages.
```

Scripts in the older XtraNormal-style format (`TITLE`, `CAST`, `(wave)`) still work.

## Files

- `talkies.py`: the command-line tool.
- `tts.py`: voices: macOS `say`, Windows speech, Linux espeak-ng, or Piper anywhere.
- `server.py`: script parsing, mouth timing, MP4 encoding, and the optional live previewer.
- `blender_render.py`: builds the set, characters, gestures and camera shots in Blender, and renders the frames.
- `web/`: the same scene in Three.js, used by `--chrome` and by the previewer. `web/three.module.js` is Three.js r170 (MIT license), kept locally so no internet is needed. Changes to the look must be made in both this folder and `blender_render.py`.
- `tools/frames.py`: renders a few still frames, for checking changes.
- `examples/`: sample scripts.

## Adding your own sets, hats, outfits and gestures

See **[Extending.md](Extending.md)**. It explains how the program fits together and walks through adding a new setting, hat, outfit, gesture, color name or camera shot, with worked examples for both renderers.

## License

MIT License, see [LICENSE](LICENSE). Copyright (c) 2026 Geoffrey Horton. `web/three.module.js` is Three.js, also MIT, by the Three.js authors.
