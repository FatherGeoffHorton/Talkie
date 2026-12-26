# Talkies Manual

Talkies turns a plain-text screenplay into a 3D cartoon movie (MP4). You write who says what, which gestures they make, and where the camera points. Talkies makes the voices, moves the mouths, animates the characters and renders the movie.

- [Setup](#setup)
  - [Getting Talkies](#getting-talkies)
  - [Installing dependencies](#installing-dependencies)
    - [macOS](#macos)
    - [Windows](#windows)
    - [Linux](#linux)
  - [Check that everything works](#check-that-everything-works)
  - [Troubleshooting](#troubleshooting)
- [Quick start](#quick-start)
- [The script language](#the-script-language)
  - [General rules](#general-rules)
  - [\[SETUP\]](#setup-1)
  - [\[CHARACTER\]](#character)
  - [\[SCRIPT\]](#script)
  - [Dialogue lines](#dialogue-lines)
  - [Gestures](#gestures)
  - [Camera shots](#camera-shots)
  - [PAUSE](#pause)
  - [Comments](#comments)
  - [Timing](#timing)
  - [What the characters do on their own](#what-the-characters-do-on-their-own)
  - [Error messages](#error-messages)
- [Voices](#voices)
- [Command-line options](#command-line-options)
- [Settings (environment variables)](#settings-environment-variables)
- [Output](#output)
- [Renderers](#renderers)
- [The live previewer](#the-live-previewer)
- [Complete example](#complete-example)

---

## Setup

Talkies is a folder of files (`talkies.py`, `tts.py`, `server.py`, `blender_render.py`, `web/` and `examples/`). [Get it from GitHub](#getting-talkies), put the folder anywhere you like, then [install its dependencies](#installing-dependencies). Once it's set up, Talkies doesn't need an internet connection.

### Getting Talkies

Talkies is on GitHub at https://github.com/FatherGeoffHorton/Talkie. There are two ways to get it.

**With git (easiest to keep up to date).** In a terminal (on Windows, PowerShell), go to the folder where you want Talkies to live, then run:

```bash
git clone https://github.com/FatherGeoffHorton/Talkie.git
cd Talkie
```

This makes a folder called `Talkie` with everything in it. To get the latest version later, `cd` into that folder and run:

```bash
git pull
```

`git pull` leaves your own scripts and movies alone, but if you've edited one of Talkies' own files, git will refuse to overwrite it until you undo or save your edit.

If you don't have git:
- macOS: run `xcode-select --install` (Apple's developer tools, which include git), or `brew install git` once you have Homebrew (below).
- Windows: `winget install Git.Git` in PowerShell, or download it from https://git-scm.com. Close and reopen PowerShell afterwards.
- Linux: `sudo apt install git` (Debian, Ubuntu), `sudo dnf install git` (Fedora) or `sudo pacman -S git` (Arch).

**Without git.** On the GitHub page, click the green **Code** button, then **Download ZIP**. Unzip it wherever you like. The folder is called `Talkie-main`; you can rename it. To update, download a new ZIP and copy your own scripts across.

### Installing dependencies

| Needed | What for |
|---|---|
| Python 3.9 or newer, with numpy | Runs Talkies and measures the voices for lip sync |
| ffmpeg | Converts audio and builds the MP4 |
| Blender (optional; tested with 5.3) | Draws the frames with the richest look. Without it, Talkies draws them with a web browser you already have (Chrome, Edge, Opera or Firefox). |
| Voices | Built into macOS and Windows. On Linux, install espeak-ng or Piper. |

**Do you need Blender?** No. Blender gives soft shadows, lamp light and blurred backgrounds in close-ups, but it's a large download, needs a decent graphics card, and takes minutes per movie. A web browser draws the same characters, gestures and camera shots in seconds, with simpler, flatter shading that suits the cartoon look. To use only a browser, skip the Blender step below. Talkies uses the browser whenever it can't find Blender, or when you add `--browser`. See [Renderers](#renderers) for a side-by-side comparison.

In the commands below, `cd` into the Talkies folder first.

#### macOS

1. **Homebrew** (if you don't have it): follow the one-line install at https://brew.sh.
2. **Python, numpy and ffmpeg:**
   ```bash
   brew install python ffmpeg numpy
   ```
   Use Homebrew's Python (`/opt/homebrew/bin/python3` on Apple Silicon, `/usr/local/bin/python3` on Intel). The `python3` that comes with macOS may ask you to install or agree to Xcode first. If plain `python3` gives you trouble, type the full path instead.
3. **Blender (optional):** download it from https://www.blender.org/download/, open the disk image, and drag Blender into Applications. (You can put it somewhere else, but then you're responsible for telling talkies where to find it. See [Settings](#settings-environment-variables)).
4. **Voices:** already installed. For better ones, see [Voices](#voices).

#### Windows

1. **Python:** install from https://www.python.org/downloads/ (tick "Add python.exe to PATH"), or in a terminal:
   ```powershell
   winget install Python.Python.3.12
   ```
2. **numpy:**
   ```powershell
   py -m pip install numpy
   ```
3. **ffmpeg:**
   ```powershell
   winget install Gyan.FFmpeg
   ```
   Close and reopen the terminal afterwards so it can find `ffmpeg`.
4. **Blender (optional):** install from https://www.blender.org/download/, or:
   ```powershell
   winget install BlenderFoundation.Blender
   ```
   Talkies looks for it in `C:\Program Files\Blender Foundation\`. If you put it somewhere else, set `TALKIES_BLENDER` (see [Settings](#settings-environment-variables)).
5. **Voices:** Windows includes David and Zira (US English). More can be added under Settings → Time & language → Speech → Manage voices.

Run Talkies with `py` instead of `python3`:

```powershell
py talkies.py examples\the_spec.txt --open
```

`py` is the Python launcher that comes with Python for Windows. It works even when Python isn't on the PATH. If typing `python` runs Python for you, you can use `python` instead of `py` wherever this manual says `py`.

#### Linux

For Debian and Ubuntu; other distributions have the same packages under similar names.

1. **Python, numpy, ffmpeg and voices:**
   ```bash
   sudo apt install python3 python3-numpy ffmpeg espeak-ng
   ```
2. **Blender (optional):** the version in apt is often old. Use one of these instead:
   ```bash
   sudo snap install blender --classic
   ```
   Or download the Linux build from https://www.blender.org/download/ and unpack it into your home folder (e.g. `~/blender-5.3.1-linux-x64/`). Talkies looks there.
3. **Better voices (recommended):** espeak-ng is clear but robotic. For natural voices, install Piper:
   - Download Piper for your computer from https://github.com/rhasspy/piper/releases and unpack it. Put the `piper` program on your PATH, or set `TALKIES_PIPER` to its full path.
   - Download one or more English voices from https://huggingface.co/rhasspy/piper-voices (under `en/`). Each voice is two files: `name.onnx` and `name.onnx.json`.
   - Put both files in a `voices/` folder inside the Talkies folder, or name a voice in your script: `Voice = voices/en_US-amy-medium.onnx`.

Blender's renderer needs a graphics card with working drivers. On a server with no screen or graphics card, use `--browser --software`, which is slower but needs neither.

### Check that everything works

1. List the voices Talkies can use:
   ```bash
   python3 talkies.py --voices
   ```
   You should see the speech engine's name and a list of voices. An error here names the missing piece.
2. Make a quick test movie:
   ```bash
   python3 talkies.py examples/the_spec.txt --draft --open
   ```
   It should print "Making voices", "Drawing with Blender" (or with Chrome, or whichever browser it found, if you skipped Blender), a progress bar, then "Done" and the movie's location, and start playing.
3. For the full-quality version, run it again without `--draft`.

### Troubleshooting

| Problem | Fix |
|---|---|
| `ModuleNotFoundError: No module named 'numpy'` | Install numpy for the same Python you run Talkies with: `python3 -m pip install numpy` (Windows: `py -m pip install numpy`). If pip refuses with "externally managed environment", use your system's package (`brew install numpy`, `sudo apt install python3-numpy`) or a virtual environment: `python3 -m venv .venv`, then `.venv/bin/pip install numpy`, then run `.venv/bin/python talkies.py …` (Windows: `.venv\Scripts\python`). |
| "ffmpeg wasn't found" | Install ffmpeg (see above), then open a new terminal. |
| "Couldn't find Blender or a web browser" | Set `TALKIES_BLENDER` to the Blender program's full path. On macOS that's inside the app: `…/Blender.app/Contents/MacOS/Blender`. |
| "No English voices found" / "No speech engine found" | Windows: add an English voice in Settings → Speech. Linux: `sudo apt install espeak-ng`, or set up Piper. |
| A voice you named is replaced by another | That voice isn't installed on this computer. Run `--voices` to see the exact names. |
| Blender fails, or frames are black | Update your graphics drivers, try `--draft`, or use `--browser`. |
| `--browser` frames are black | Add `--software`. |
| `--browser` hangs or fails | Make sure `web/three.module.js` is in the Talkies folder; the browser loads its 3D library from there. |

**Tested so far:** macOS (Apple Silicon, Blender 5.3.1) and Windows. The Linux voice handling and Blender/browser searches were tested with simulated output but haven't yet been run on a real Linux computer.

---

## Quick start

```
[SETUP]
Title = "Hello"

[CHARACTER]
Name = Ann
Sex = F

[CHARACTER]
Name = Bob
Sex = M

[SCRIPT]
Ann: [wave] Hi, Bob.
Bob: [nod] Hi, Ann.
```

Save that as `hello.txt`, then run:

```bash
python3 talkies.py hello.txt --open
```

On Windows, type `py` instead of `python3`.

## Quick tips:

Develop your scripts using --browser at low resolution because that renders **much** faster. If you want higher-res output, do that once you're happy with the script in general.

---

## The script language

### General rules

A script has three sections, in this order, each starting with its name in square brackets on a line of its own:

| Section | How many | What goes in it |
|---|---|---|
| `[SETUP]` | Exactly one, first | The movie's title, setting and style |
| `[CHARACTER]` | One per character (1 to 4) | That character's name, look and voice |
| `[SCRIPT]` | One, last | Dialogue, gestures, camera shots and pauses |

- **Nothing is case-sensitive.** Section names, setting names, values, camera shots, gestures and character names can be written in any case: `[setup]`, `SEX = f`, `[closeup pam]` and `pam:` all work.
- Each line is one instruction. Spaces at the start and end of a line are ignored, and so are blank lines.
- In `[SETUP]` and `[CHARACTER]`, each line is a setting written `Setting = value`. Spaces around `=` are optional, and a value may be put in quotes: `Title = "The Spec"`. A setting can be left empty (`Voice =`) to use the default, or left out.
- An unknown setting, or a value Talkies doesn't know, produces an error that names the line and lists what's allowed.
- The file is read as UTF-8 text.

### [SETUP]

`[SETUP]` must be the first section, even if all its settings are left out.

```
[SETUP]
Title = "The Spec"
Setting = room
Style = normal
```

| Setting | Values | Default | Meaning |
|---|---|---|---|
| `Title` | Any text | `Untitled` | Names the movie, and the output file (`movies/The_Spec.mp4`). Characters other than letters, digits, spaces, `-` and `_` are dropped from the file name. |
| `Setting` | `room`, `park`, `lab`, `beach` | `room` | The background; see below. |
| `Style` | `normal`, `toon` | `normal` | How the movie is drawn; see below. |
| `Resolution` | `240p`, `360p`, `480p`, `540p`, `720p`, `1080p`, `1440p`, `4K`, or a size such as `640x360` | `720p` | The picture size; see below. |
| `TALKIES_BLENDER`, `TALKIES_BROWSER`, `TALKIES_TTS`, `TALKIES_PIPER` | As for the [environment variables](#settings-environment-variables) | Not set | Where to find Blender, the browser for `--browser`, or Piper, and which speech engine to use, for this script. The short names `Blender`, `Browser`, `TTS` and `Piper` also work. |

**Resolution.** The size of the movie's picture, in pixels:

| Resolution | Size | Notes |
|---|---|---|
| `240p` | 426 × 240 | Tiny, like early web video. Very fast to render. |
| `360p` | 640 × 360 | About the size of XtraNormal-era web videos |
| `480p` | 854 × 480 | |
| `540p` | 960 × 540 | |
| `720p` (also `HD`) | 1280 × 720 | The default |
| `1080p` (also `Full HD`) | 1920 × 1080 | About twice as slow as 720p in Blender |
| `1440p` | 2560 × 1440 | |
| `4K` (also `2160p`) | 3840 × 2160 | About nine times as many pixels as 720p, so very slow in Blender |

You can also give any size as `WIDTHxHEIGHT`, such as `640x480` for the older 4:3 TV shape. Widths can be 128 to 3840 and heights 96 to 2160, and the picture can be from twice as tall as it is wide to three times as wide as it is tall. Odd numbers are rounded down to even ones, which the MP4 format needs. Shots frame the same height at any shape, so a narrower picture shows less at the sides and a wider one shows more.

The `--resolution` command-line option overrides the script's Resolution.

**Settings (backgrounds).**

| Setting | What it is |
|---|---|
| `room` (also `living room`) | A living room: wooden floor, round rug, walls with a window, framed picture, potted plant and a lit floor lamp |
| `park` | Grass, a path, low-poly trees, a bench, clouds and a blue sky |
| `beach` (also `seaside`) | Sand, the sea, a red beach umbrella, a towel and a ball, under a blue sky |
| `lab` (also `computer lab`) | A computer lab: tiled floor, three desks with six computers showing code, office chairs, a whiteboard with a diagram, a wall clock, a poster and a server rack with status lights |

Spaces, `_` and `-` are ignored, so `Setting = Computer Lab` works.

**Styles.**

| Style | Look |
|---|---|
| `normal` (also `3d`) | Smooth 3D shading, soft shadows, and in Blender a blurred background in close-ups |
| `toon` (also `cartoon`, `cel`, `cel shaded`) | Like a hand-drawn cartoon: each surface is one flat color, with no shading or shadows, solid things get black ink outlines, and nothing is blurred |

The `--style` command-line option overrides the script's Style, so you can render the same script both ways without editing it. The toon style works with every setting, gesture and camera shot, in both Blender and the browser (`--browser`). In Blender it renders about twice as fast as `normal`, because there's no lens blur and the shading is simpler. Outlines are a fixed thickness in the scene, so they look bolder in close-ups than in wide shots.

### [CHARACTER]

One `[CHARACTER]` block is required for each character in the script. Each `[CHARACTER]` section describes only one character. Only `Name` is required.

```
[CHARACTER]
Name = Pam
Sex = F
Skin = tan
Hair = black
Hat = none
Outfit = robes
OutfitColor = navy
Voice = Samantha
Speed = 155
```

| Setting | Values | Default | Meaning |
|---|---|---|---|
| `Name` | One word: letters, digits, `_`, `-` and `'` | – (required) | What the character is called in the script. Two characters can't share a name. The name is never spoken in the output (unless a character uses it). |
| `Sex` | `M` or `F` (also `male`, `female`) | Not set | Picks a male or female default voice, and the hair style and build; see below. |
| `Skin` | `light`, `fair`, `medium`, `tan`, `brown`, `dark`, or a hex code | A different tone for each character | Head and hands |
| `Hair` | `brown`, `black`, `gray` (or `grey`), `red`, `blond`, `auburn`, `white`, `none`, or a hex code | Dark brown, black, auburn, brown in turn | Hair color. `none` (or `bald`) means no hair. |
| `Hat` | `none`, `cap`, `top`, `bow`, `beanie` | `none` | `cap` is a baseball cap in a shade of the outfit color, `top` a top hat with a band in the outfit color, `bow` a hair bow in the outfit color, `beanie` a knit cap with a pompom in shades of the outfit color. `top hat` and `knit cap` also work. |
| `Outfit` | `normal`, `robes` | `normal` | `normal` is a shirt and dark trousers. `robes` is a long plain robe, fitted at the shoulders and flaring slightly to the ankles, with long sleeves. |
| `OutfitColor` | A color name (below) or a hex code | Blue, red, green, purple, orange, teal in turn | Shirt and sleeves, or the robe |
| `CapColor` | A color name or a hex code | A darker shade of the outfit color | The baseball cap, with `Hat = cap`. `Cap_Color` also works. |
| `BowColor` | A color name or a hex code | The outfit color | The hair bow, with `Hat = bow`. `Bow_Color` also works. |
| `Voice` | A voice name, or the path to a Piper `.onnx` voice file, or several of these separated by commas | A default voice; see [Voices](#voices) | Who speaks the lines. With several, the first one this computer has is used; see [Voices](#voices). |
| `Speed` | Words per minute, 60 to 400 | `165` | How fast the character talks |

**Color names** for `OutfitColor`, `CapColor` and `BowColor`: red, orange, yellow, green, blue, purple, pink, brown, black, white, gray (or grey), navy, teal, maroon, gold, tan, beige, olive, cyan, violet, crimson, lavender, silver.

**Hex codes** start with `0x`, followed by 6 or 3 hex digits: `0x3b7dd8`, or `0x38d` for `0x3388dd`. They're written with `0x` rather than `#` because `#` starts a comment; `OutfitColor = #3b7dd8` is therefore an error.

**What the Sex setting does.**
- **Voice:** if `Voice` is empty, the character gets an unused default voice of that sex. Talkies knows the sex of the usual macOS, Windows, espeak and Piper voices. A voice named in `Voice` is always used as asked, whatever its sex.
- **Hair:** `M` (or no Sex) has short hair covering the top and back of the head down to the ears. `F` has a chin-length bob, open at the face.
- **Build:** `F` has slightly narrower shoulders and body.

Hair shows under hats, so a character with a cap still has hair at the back and sides.

**Positions.** Characters stand on an arc that opens toward the audience, facing its center, so they mostly face each other. They go left to right in the order of their `[CHARACTER]` sections:
- **One** faces the audience.
- **Two** face each other, each turned a little toward the audience (140° apart on the arc).
- **Three:** the first and third stand like a pair, and the second stands at the back between them, facing the audience (70° apart).
- **Four** are evenly spaced around the arc (35° apart).

### [SCRIPT]

```
[SCRIPT]
[WIDE]
Gary: [wave] Morning, Pam. [CLOSEUP Pam] Did you read the spec I sent?
Pam: [nod] I did. All forty pages.
[PAUSE 1]
```

The script has three kinds of line:

| Line | Looks like | Purpose |
|---|---|---|
| Dialogue | `Name: words` | A character speaks |
| Camera shot | `[SHOT]` or `[SHOT Name]` on its own line | Changes the camera from the next line of dialogue |
| Pause | `[PAUSE seconds]` on its own line | Silence between lines. It can also go [inside a line](#pause). |

Any other line is an error, and Talkies names the line number.

### Dialogue lines

```
Name: What the character says.
Name: [gesture] Words, [CAMERA SHOT] more words [gesture] and more.
```

- The name comes first, then a colon. The name must match the name in a `[CHARACTER]` block.
- Everything after the colon is spoken, except what's in brackets, in parentheses, or after a comment marker.
- **Square brackets** hold a gesture, a camera shot, a `[LOOK Name]` or a `[PAUSE]`, anywhere in the line. It happens at that point in the speech: `Gary: Good morning, [CLOSEUP] everyone!` cuts to a close-up just before "everyone". See [Gestures](#gestures) and [Camera shots](#camera-shots).
- **Parentheses** can also hold a gesture. Anything else in parentheses is ignored.
- Each dialogue line is spoken separately, with a short gap between lines. To keep talking with the same character, write the name again on the next line.

**How a mid-line marker is timed.** Talkies works out how far through the words the marker is, then moves it to the nearest quiet moment in the voice, usually the gap between two words. Commas help: `Good morning, [CLOSEUP] everyone!` cuts in the pause after the comma.

Punctuation affects the voice: commas and periods add small pauses, and a question mark often makes the voice rise. You can write words phonetically if a voice says them wrong: `Kway-sar` instead of `Qasar`.

### Gestures

Write the gesture name in square brackets inside a dialogue line, at the point where it should start. Spaces don't matter: `[Thumbs Up]` is the same as `[thumbsup]`.

| Gesture | What happens | Length |
|---|---|---|
| `wave` | Raises the right arm and waves | 1.6 s |
| `point` | Points forward with the right arm, leaning in slightly | 1.4 s |
| `shrug` | Both forearms out, shoulders up, head tilted, eyebrows raised | 1.3 s |
| `nod` | Nods yes | 1.1 s |
| `shake` | Shakes head no | 1.2 s |
| `facepalm` | Right hand to face, head down | 2.0 s |
| `armsup` | Both arms straight up, eyebrows raised (excitement or exasperation) | 1.6 s |
| `think` | Hand to chin, head tilted, other arm folded | 2.2 s |
| `thumbsup` | Right forearm forward with the thumb up, a little pump, a nod and raised eyebrows | 1.8 s |
| `bow` | Bends forward at the waist with the head down, then straightens up | 1.8 s |
| `sad` | Turns from whoever they were facing toward the audience, looks down and slowly shakes the head, shoulders slumped | 2.4 s |
| `laugh` | Head thrown back and bobbing, shoulders shaking, mouth open, eyes squeezed and eyebrows raised. The mouth opens even when the character isn't speaking. | 2.0 s |

`[bow]` the gesture and `Hat = bow` the hair bow are unrelated; which one you mean is clear from where it's written.

A gesture lasts its own length, whatever the length of the line, and eases in and out smoothly. A line can have several gestures; each one replaces the one before. A long gesture can carry on into the character's next line.

**Gestures that overlap.** If a character starts a new gesture before the previous one has finished, the previous one stops at once and the new one eases in from the resting pose. The character's arms and head jump back to rest in a single frame, which looks like a jerk. To avoid it, leave enough speech between two gestures for the first to finish; the table gives each gesture's length.

**Gestures by other characters, or several at once.** By default, a gesture embedded in a dialogue line is done by whoever is speaking. To have others do it, put their names after the gesture, the way camera shots take a name. `ALL` (or `everyone`) means the whole cast:

```
Gary: Thank you all for coming. [wave Pam and Ruth] Say goodbye.
Ruth: [thumbsup Gary, Pam] That went well.
[bow ALL]
```

- In the first line, Pam and Ruth wave while Gary talks. Gary doesn't wave unless you name him too.
- In the second, Gary and Pam give a thumbs-up as Ruth starts speaking.
- On a line of its own, as in the third, everyone named does the gesture together and the movie waits for it to finish before the next line. A gesture on a line of its own needs names: `[bow]` alone is an error, because nobody is speaking.

Names can be separated by spaces, commas or `and`, and ignore case. Each character still does one gesture at a time: a new one replaces the one before.

### Camera shots

A camera shot on a line of its own takes effect when the next line of dialogue starts. Inside a dialogue line, it takes effect at that point in the speech. Either way it stays until the next camera shot. During each shot the camera creeps slowly forward, so even long shots aren't completely still.

| Shot | What you see |
|---|---|
| `[WIDE]` | The whole set and everyone in it, from a distance |
| `[TWO SHOT]` (or `[TWO]`) | Everyone, closer, from about the waist up |
| `[CLOSEUP Name]` (or `[CLOSE Name]`) | Head-and-shoulders close-up of that character |
| `[OVER Name]` | From behind and to the side of that character, looking at whoever is talking to them. Their head frames one edge of the picture without covering the speaker. |
| `[LOW Name]` | Looking up at that character from below, which makes them look big or dramatic |
| `[HIGH]` | Looking down from above at everyone |
| `[HIGH Name]` | Looking down from above, centered on that character |
| `[AUTO]` | The camera picks a shot for every line (see below) |

**The opening shot.** A movie opens with `WIDE` unless you choose another shot. To choose one, put it in `[SCRIPT]` before the first line of dialogue (and before any pause or group gesture). It's used from the very first frame:

```
[SCRIPT]
[CLOSEUP Pam]
Pam: You're late.
```

`[AUTO]` works there too; the movie then opens with AUTO's first shot.

**Leaving out the name.** `CLOSEUP`, `OVER` and `LOW` need a character, but you can leave the name out:
- Inside a line, `[CLOSEUP]` and `[LOW]` mean the speaker, and `[OVER]` means over the shoulder of whoever the speaker is talking to.
- On its own line, `[CLOSEUP]` and `[LOW]` mean whoever speaks next, and `[OVER]` means over the shoulder of whoever they're talking to.

**Who someone is talking to.** If the line says `[LOOK Name]`, it's that person (see [Who the speaker looks at](#who-the-speaker-looks-at)). Otherwise Talkies guesses from who has been speaking. It picks the first of these that exists:
1. The last person other than the speaker who spoke before this point in the script.
2. Otherwise (near the start, before anyone else has spoken), the next person other than the speaker who speaks after it.
3. Otherwise (the speaker is the only one with lines), the first other character in the cast, in the order they're listed.

So in a conversation between Gary and Pam, Gary is talking to Pam and Pam to Gary. With three or more characters the guess can be wrong. For example, if Pam answers Gary and then turns to Sam, the guess is still Gary. When that happens, say who it is: `[LOOK Sam]`, or `[OVER Sam]` for a shot over Sam's shoulder.

**OVER in detail.** `[OVER Pam]` looks past Pam toward the next character, other than Pam, who speaks. When someone else starts talking during the shot, the camera turns to them, still from behind Pam. If another character is in the camera's way, it moves further out or closer in for a clear view.

**AUTO in detail.** After `[AUTO]`, every line gets its own shot. The rules, counting lines from the AUTO:
- The 1st line, and every 5th line after it (5th, 10th, …), is a `TWO SHOT`.
- On other even-numbered lines, when the speaker has changed, the shot is `OVER` the previous speaker's shoulder, looking at the new one. If the line starts with a `[LOOK Name]`, it's over that person's shoulder instead.
- Otherwise the shot is a `CLOSEUP` on whoever is talking.

AUTO stays on until the next camera shot.

**Blurred backgrounds.** In Blender's full-quality mode with the `normal` style, CLOSEUP and OVER shots blur the background like a real camera lens, keeping the face in focus.

### PAUSE

```
[PAUSE 1.5]
```

Silence for that many seconds (0 to 30; decimals allowed). `[PAUSE]` alone means 1 second. Characters keep breathing and blinking during a pause, and the current shot continues. Use it for comic timing.

On a line of its own, it's a silence between lines. Inside a line, the speaker stops talking, waits, then goes on:

```
Gary: Well, [PAUSE 1.5] I suppose so.
```

- The words on each side of the pause are spoken separately, so the pause falls exactly where you put it. The voice may sound as if it's ending a sentence just before it; a comma there helps.
- Other markers happen before or after the pause, in the order you write them. `Well, [PAUSE 2] [CLOSEUP] I suppose so.` waits, then cuts to the close-up as Gary starts again. `Well, [CLOSEUP] [PAUSE 2] I suppose so.` cuts first, then waits.

### Comments

Comments are notes to yourself; Talkies ignores them.

| Comment | Looks like | Ignores |
|---|---|---|
| Line comment | `# note` or `// note` | From the marker to the end of the line |
| Block comment | `/* note */` | Everything between the markers, across any number of lines |

Line comments can start a line or follow other text: `Setting = lab   # for the demo`. To count as a comment, `#` or `//` must be at the start of the line or after a space, so `https://example.com` in dialogue is spoken, not cut off. To have a character say a `#`, write `\#`: `Pam: We're \#1!`

### Timing

The script's timing comes from the voices themselves:

| Part | Length |
|---|---|
| Before the first line | 0.7 s |
| Each line | As long as the voice takes to say it |
| Between lines | 0.3 s |
| `[PAUSE n]`, on its own line or inside one | n seconds |
| After the last line | 1.2 s |

To slow a conversation down, use `[PAUSE]`, a lower `Speed`, or commas and periods in the text.

### Who the speaker looks at

Unless you say otherwise, a speaker looks at whoever else spoke last. With three or more characters that's often the wrong person. To choose, put `[LOOK Name]` in the line:

```
Al: We have a question for you.
Bea: [LOOK Walt] Is it true? [LOOK Al] Or did you make it up?
```

Bea talks to Walt, then turns to Al partway through. Without the first `[LOOK]`, she would look at Al, because he spoke last.

- At the start of a line, `[LOOK]` sets who the speaker looks at from the first word. Later in the line, the speaker turns at that point.
- It lasts to the end of the line. If the same character also speaks the next line, they keep looking at the same person.
- `[LOOK AT Walt]` means the same thing.
- It only affects the speaker; everyone else looks at whoever is speaking. It has to be inside a dialogue line, in square brackets, and name one other character.
- The camera follows it: `[OVER]` without a name, and `[AUTO]`'s over-the-shoulder shots, go over the shoulder of the person being looked at.

`[OVER Walt]` also makes the speaker look at Walt. If a line has both, `[LOOK]` decides where the speaker looks.

### What the characters do on their own

You don't need to direct these; they happen automatically:

- **Mouths** open and close with the loudness of the voice, and widen or narrow with the brightness of the sound ("ee" versus "oh").
- **Looking:** whoever is listening turns their head and eyes toward the speaker. The speaker looks at whoever else spoke last, unless you choose someone with [`[LOOK Name]`](#who-the-speaker-looks-at) or the line is shot `OVER` someone else's shoulder: then the speaker looks at that person. So `Packy: [OVER Barry] We won.` has Packy look at Barry, whoever spoke last. Heads turn smoothly at the start of each line.
- **Talking hands:** while speaking, the right forearm moves in time with the words.
- **Idle motion:** everyone breathes, sways slightly and blinks every few seconds, each on their own rhythm.
- **Eyebrows** lift slightly on loud syllables, and more during `shrug`, `armsup`, `thumbsup` and `laugh`. Under a cap, they stop just below the brim.

### Error messages

Mistakes stop the run before anything is drawn, with a message such as:

```
Script problem: Line 1: a script starts with [SETUP], before [CHARACTER].
Script problem: Line 9: this [CHARACTER] has no Name.
Script problem: Line 10: # starts a comment. Write hex colors with 0x: 0x3b7dd8
Script problem: Line 4: TALKIES_TTS should be say, sapi or espeak, not 'festival'
Script problem: Line 11: Sex should be M or F, not 'X'
Script problem: Line 12: Hat should be one of none, cap, top, bow, beanie; not 'Y'
Script problem: Line 13: [CHARACTER] has no setting 'Eyes'. Settings: Hair, Hat, Name, Outfit, OutfitColor, Sex, Skin, Speed, Voice
Script problem: Line 25: Bo has no [CHARACTER] section.
Script problem: Line 27: '[dance]' isn't a camera shot or gesture. Cameras: WIDE, TWO SHOT, CLOSEUP, OVER, LOW, HIGH, AUTO. Gestures: armsup, bow, facepalm, laugh, nod, point, sad, shake, shrug, think, thumbsup, wave. Or LOOK and a name, for who the speaker looks at.
Script problem: Line 30: a gesture goes inside a character's line, e.g.  Pam: [wave] Hello.
Script problem: Line 31: PAUSE needs a number of seconds
```

---

## Voices

Talkies uses the speech voices already on the computer. To see them and the order in which characters get them by default, run:

```bash
python3 talkies.py --voices
```

| System | Engine | Default voices, in order (when installed) |
|---|---|---|
| macOS | `say` | Daniel, Samantha, Rishi, Karen, Moira, Tessa |
| Windows | Windows speech (SAPI, run through PowerShell) | Microsoft David Desktop, Microsoft Zira Desktop, Microsoft Mark, Microsoft Hazel Desktop, Microsoft George, Microsoft Susan |
| Linux | espeak-ng (or espeak) | en-us+m3, en-us+f3, en-gb+m4, en-gb+f2, en-us+m7, en-gb+f4 |
| Any | Piper (optional) | Any `.onnx` voice model you download |

**Defaults and Sex.** A character with no `Voice` gets the first default voice no other character is using. If the character has a `Sex`, Talkies picks a voice of that sex: it knows which of the usual macOS, Windows and espeak voices, and common Piper models, are male and which female. If there's no unused voice of that sex, it reuses one of that sex before falling back to any voice.

**How `Voice` is matched.** Talkies first looks for an installed voice with exactly that name, ignoring case. Failing that, it takes the first voice whose name contains what you typed. So `Voice = zira` finds "Microsoft Zira Desktop", and `Voice = Daniel` finds "Daniel (English (UK))".

**Scripts move between computers.** If a script asks for a voice this computer doesn't have, Talkies uses a default voice instead and prints a note:

```
note: Voice "Microsoft Zira Desktop" isn't on this computer; using "Samantha (English (US))" instead.
```

Substitutes avoid voices other characters already use, as long as enough voices are installed.

**Alternate voices.** To choose the substitute yourself, list more than one voice, separated by commas. Talkies uses the first one this computer has, matching each as described above:

```
Voice = Daniel, David, en-gb+m4
```

This uses Daniel on a Mac, David on Windows and the espeak voice `en-gb+m4` on Linux. A Piper `.onnx` file can be one of the choices. If none of them is found, Talkies uses a default voice and says so:

```
note: None of the voices "Daniel, David, en-gb+m4" is on this computer; using "Samantha (English (US))" instead.
```

**Better voices.**
- macOS: download free Enhanced or Premium voices under System Settings → Accessibility → Spoken Content → System Voice → Manage Voices. Then use them by name, e.g. `Voice = Ava (Premium)`.
- Windows: add voices under Settings → Time & language → Speech. Only voices that appear in the classic speech list ("Desktop" voices) can be used; the newer "Natural" voices aren't available to other programs.
- Linux, or anywhere: install [Piper](https://github.com/rhasspy/piper) and download a voice. A voice is a `.onnx` file plus a matching `.onnx.json` file. Use it with `Voice = path/to/en_US-lessac-medium.onnx`, or put the models in a `voices/` folder next to `talkies.py`; on a computer with no other voices, Talkies uses them automatically.
- Robot voices for a retro feel: on macOS try Fred, Ralph, Junior or Zarvox.

**Speed.** On macOS and with espeak, `Speed` is words per minute. Windows speech only has 21 speed steps, so Talkies picks the closest one. For Piper, Talkies adjusts the speaking speed relative to 165 words per minute.

---

## Command-line options

```
python3 talkies.py SCRIPT [options]
python3 talkies.py --voices
```

| Option | Meaning |
|---|---|
| `SCRIPT` | The screenplay text file |
| `-o FILE`, `--output FILE` | Where to write the MP4. Folders are created if needed. Default: `movies/<Title>.mp4` next to `talkies.py` |
| `--overwrite` | If the movie already exists, replace it without asking |
| `--open` | Play the movie when it's done, in the system's default video player |
| `--style normal`, `--style toon` | The look of the movie. Overrides the script's [Style](#setup-1). |
| `--resolution SIZE` | The picture size: `240p`, `360p`, `480p`, `540p`, `720p`, `1080p`, `1440p`, `4K`, or a size such as `640x360`. Overrides the script's [Resolution](#setup-1). |
| `--draft` | Blender only: a faster, rougher render (fewer smoothing samples, no background blur) for checking timing and camera work |
| `--browser` | Draw with a web browser running invisibly instead of Blender. Much faster, with simpler lighting and no background blur. Talkies looks for Chrome, Chromium, Edge and then Firefox; set `TALKIES_BROWSER` to use another, such as Opera. |
| `--software` | With `--browser`: draw without the graphics card. Slow, but try it if frames come out black. |
| `--voices` | List the speech engine and voices on this computer, then exit |
| `--timeout SECONDS` | Give up if drawing takes longer than this. Default 3600 (one hour). |
| `-h`, `--help` | Show the options |

**If the movie already exists,** Talkies asks before doing anything else:

```
movies/The_Spec.mp4 already exists. Replace it? [y/N]
```

Type `y` to replace it. Anything else, or just Enter, stops without changing anything. To keep both movies, change the script's `Title` or choose another file name with `-o`. The old movie stays in place until the new one is finished, so cancelling partway doesn't lose it. When Talkies runs where nobody can answer, such as from another program, it stops with an error instead of asking, unless you add `--overwrite`.

While it works, Talkies shows a progress bar with frames per second and an estimate of the time left. Press Ctrl+C to cancel.

---

## Settings (environment variables)

All of these are optional. Except for `PORT`, each one can also be given in a script's `[SETUP]` section, for that script only:

```
[SETUP]
Title = "The Spec"
TALKIES_BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"
TALKIES_TTS = say
```

- **A setting in the script takes priority** over the same environment variable.
- **Scripts can still move between computers.** If the script names a program this computer doesn't have (say, a Mac path on Windows), or a speech engine it can't run (`sapi` on a Mac), Talkies prints a note and carries on as if the setting weren't there: it uses the environment variable if there is one, and otherwise looks in the usual places.
- `TALKIES_TTS` must be `say`, `sapi` or `espeak`; anything else is a script error.

| Setting | Meaning | Example |
|---|---|---|
| `TALKIES_BLENDER` | Full path to the Blender program, if Talkies doesn't find it | macOS: `/Applications/Blender.app/Contents/MacOS/Blender`; Windows: `C:\Program Files\Blender Foundation\Blender 5.3\blender.exe` |
| `TALKIES_BROWSER` | Full path to the browser for `--browser`: Chrome, Chromium, Edge, Firefox, or another browser built on Chrome, such as Opera or Brave | macOS: `/Applications/Opera.app/Contents/MacOS/Opera`; Windows: `C:\Program Files\Mozilla Firefox\firefox.exe` |
| `TALKIES_TTS` | Force a speech engine: `say`, `sapi` or `espeak` | `espeak` |
| `TALKIES_PIPER` | Full path to the `piper` program, if it isn't on the PATH | `/home/me/piper/piper` |
| `PORT` | Port for the live previewer (`server.py`) | `8765` |

To set one for a single run:

```bash
TALKIES_BLENDER=/path/to/blender python3 talkies.py script.txt
```

On Windows (PowerShell):

```powershell
$env:TALKIES_BLENDER = "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"; py talkies.py script.txt
```

**Where Talkies looks for Blender if `TALKIES_BLENDER` isn't set:**
- Every system: `blender` on the PATH.
- macOS: `/Applications` and `~/Applications`.
- Windows: `Program Files\Blender Foundation\Blender *\blender.exe` (newest version first), and Steam's Blender.
- Linux: `/snap/bin/blender`, `/usr/local/bin/blender`, `/opt/blender*/blender`, `~/blender*/blender`, `~/Applications/blender*/blender`.

---

## Output

- **Video:** MP4, 1280 × 720 unless you choose another [Resolution](#setup-1), 24 frames per second, H.264 (high quality, CRF 18). It plays almost everywhere, and uploads to YouTube and social sites as-is.
- **Sound:** AAC, 48 kHz, mono.
- The temporary frames and sound files are deleted when the run finishes, even if it fails.

---

## Renderers

| | Blender (if installed) | Browser (`--browser`, or when Blender isn't installed) |
|---|---|---|
| Speed | About 1 second per frame at full quality (a 20-second movie takes about 8 minutes on an Apple Silicon Mac); `--draft` is about 4 times faster | Many frames per second (seconds per movie) |
| Look (`normal` style) | Soft shadows, light from the floor lamp, background blur in close-ups | Simpler lighting, no background blur |
| Look (`toon` style) | Flat colors, ink outlines, no shading or shadows | The same as Blender |
| Needs | Blender | Chrome, Edge, Firefox, or another browser built on Chrome, such as Opera |

Both draw the same set, characters, gestures and camera shots. The Blender version is in `blender_render.py`; the browser version is in `web/movie.js`. All the browsers draw the same picture.

---

## The live previewer

`python3 server.py` starts a small web page at http://localhost:8765. There you can type a script, press **Preview** to watch it instantly with sound, and **Make MP4** to save it with the browser renderer. It asks first if a movie with that title already exists. It's handy for working out timing and camera shots before a full Blender render.

---

## Complete example

```
/* A short scene using most features.
   This is examples/the_spec.txt, with a few extras. */
[SETUP]
Title = "The Spec"
Setting = room
Style = normal          # change to toon for the cartoon look

[CHARACTER]
Name = Gary
Sex = M
Hair = brown
Hat = cap
OutfitColor = blue
Voice = Daniel

[CHARACTER]
Name = Pam
Sex = F
Skin = tan
Hair = black
OutfitColor = 0xd9534f  // a hex code works too
Voice = Samantha
Speed = 155

[SCRIPT]
[WIDE]
Gary: [wave] Morning, Pam. [CLOSEUP Pam] Did you read the spec I sent?
Pam: [nod] I did. All forty pages.
[OVER Pam]
Gary: [point] And?
[CLOSEUP]
Pam: [think] Page twelve says the button should be blue.
Pam: Page thirteen says the button should not exist.
[TWO SHOT]
Gary: [shrug] Both can be true.
[PAUSE 1]
[CLOSEUP Pam]
Pam: [facepalm] I am going to lunch.
[LOW Gary]
Gary: [armsup] It is ten in the morning!
[WIDE]
Pam: [shake] Lunch. (she leaves)
```
