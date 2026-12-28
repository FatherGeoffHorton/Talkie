# Extending Talkies

How to add your own settings (backgrounds), hats, outfits, gestures, colors and camera shots. For how to *use* Talkies, see [Manual.md](Manual.md).

- [How Talkies is put together](#how-talkies-is-put-together)
- [Two places to change](#two-places-to-change)
- [Building blocks](#building-blocks)
- [Checking your work](#checking-your-work)
- [Adding a setting (background)](#adding-a-setting-background)
- [Adding a hat](#adding-a-hat)
- [Adding an outfit](#adding-an-outfit)
- [Adding a gesture](#adding-a-gesture)
- [Adding color names](#adding-color-names)
- [Adding a camera shot](#adding-a-camera-shot)
- [Before you share a change](#before-you-share-a-change)

---

## How Talkies is put together

```
script.txt ──► server.py ──► plan.json ──► web/movie.js ──► frames ──► MP4
               (parse, voices,             (draws in a web browser)
                timing, mouth shapes)
```

| File | What it does |
|---|---|
| `talkies.py` | The command-line tool. Finds a web browser, runs the steps, shows progress. |
| `server.py` | Reads the script, checks it, makes the voices, works out the timing and mouth movements, and writes `plan.json`. Also encodes the MP4 and runs the live previewer. |
| `tts.py` | The speech engines: macOS `say`, Windows SAPI, espeak-ng, Piper. |
| `web/movie.js` | Builds the scene with Three.js, animates it and draws each frame. |
| `web/render.html`, `web/index.html`, `web/app.js` | The headless render page, and the previewer page. |
| `tools/frames.py` | Renders a few still frames, for checking changes. |
| `tests/` | Automatic tests. |

`plan.json` is the contract between `server.py` and `movie.js`. It holds the title, set, style, picture size, each character's settings (name, sex, colors, hat, hair, outfit, voice), a timeline of camera, pause, action and line events, a list of `actions` (who starts which gesture when) and a list of `balloons` (whose, what they say, and when). Line events carry their start and end times and the mouth-shape track, plus one track in `with` for each other character speaking the same line. `movie.js` never reads the script, only the plan.

## Two places to change

When you add something:

1. Add its **name** to the list in `server.py`, so scripts can use it and get a helpful error for misspellings. Without this, the parser rejects the new name.
2. Build it in **`web/movie.js`**.
3. Add it to **[Manual.md](Manual.md)** and to the help table in **`web/index.html`**.

## Building blocks

### Coordinates

Coordinates are in meters:

- **Y is up.** The floor is at `y = 0`.
- **The audience looks toward −Z.** Characters stand around `z = 0`, on an arc that opens toward the default camera, at `+Z`. The back wall of the room is at `z = −2.6`.
- **X is left to right** as the audience sees it. Characters stand on an arc and face its center. `ARCS` in `movie.js` gives its radius and each character's angle for 1 to 4 characters, and `places()` turns that into positions. The outermost stand at `x` = ±1.05 (two), ±1.5 (three) or ±1.8 (four), and `z` runs from about −0.55 to 0.55.
- Characters are about 2 m tall with a hat.

### Making shapes

Shapes are [Three.js geometries](https://threejs.org/docs/):

| Shape | Code |
|---|---|
| Sphere (or part of one) | `new THREE.SphereGeometry(r, ws, hs, phi0, phil, th0, thl)` |
| Capsule | `new THREE.CapsuleGeometry(r, length, 4, 12)` |
| Cylinder or cone | `new THREE.CylinderGeometry(rTop, rBottom, h, n, 1, openEnded, th0, thl)` |
| Box | `new THREE.BoxGeometry(w, h, d)` |
| Flat rectangle | `new THREE.PlaneGeometry(w, h)` |
| Flat disc | `new THREE.CircleGeometry(r, n)` |
| Flat ring | `new THREE.RingGeometry(rInner, rOuter, n)` |
| Low-poly blob (bushes) | `new THREE.IcosahedronGeometry(r, 0)` with `flatShading: true` |

Placing them:

| | Code |
|---|---|
| Material | `mat('#3b7dd8', { roughness: 0.75 })` |
| Glowing, unlit color | `basicMat('#bfe4ff')` |
| Add a shape | `parent.add(mesh(shape, material, { pos, rot, scale, shadow }))` |
| Group of shapes | `const g = grp(parent, pos, rot)` |

- `pos`, `rot` and `scale` are `[x, y, z]`. Rotations are in radians.
- `shadow: false` is for flat things that lie on a surface (rugs, posters, floor lines). They don't cast shadows.
- **Cartoon outlines come for free.** In the toon style, `mesh` gives every shadow-casting shape a black ink outline. Pass `outline: 0` to leave one off, or a number for a thinner one (eyes use `0.006`).
- Use `mat()` rather than making materials yourself: it switches to flat cartoon shading in the toon style.

## Checking your work

Run the automatic tests, which take a few seconds:

```bash
python3 -m unittest discover tests
```

They check script reading, error messages and timing, not how things look. For that, save a few still frames:

```bash
python3 tools/frames.py examples/the_spec.txt 30,120,300
```

The frames go to `frames/` as `frame_00030.jpg` and so on. Frame numbers are at 24 per second, so frame 120 is 5 seconds in. Add `--style toon` to check the cartoon look.

Write a short test script that shows off your change. Use `[WIDE]`, `[CLOSEUP Name]`, `[OVER Name]` and `[LOW Name]` to see it from several sides, since the over-the-shoulder and low shots look at the scene from angles a wide shot doesn't. For a gesture, pick frames spread through it.

## Adding a setting (background)

As an example, here's how the `beach` setting was added. (The code is slightly shortened: the real one also has a towel and a ball.) For your own setting, do the same with a new name.

**1. `server.py`**: add the name, and any other names people might use for it:

```python
SETS = ["room", "park", "lab", "beach"]
SET_ALIASES = {"livingroom": "room", "computerlab": "lab", "seaside": "beach"}
```

Names are matched after lowercasing and removing spaces, `_` and `-`, so `Computer Lab` becomes `computerlab`.

**2. `web/movie.js`**: in `buildSet(name)`, add a branch. Lights are already set up above the branches (a warm sun and a fill light). Each set chooses its own sky or wall color with `scene.background`, and optionally `scene.fog`:

```js
  } else if (name === 'beach') {
    scene.background = new THREE.Color('#a8dcf7');
    scene.fog = null;
    g.add(mesh(new THREE.CircleGeometry(80, 64), mat('#e8d3a0'), { rot: [-Math.PI / 2, 0, 0], shadow: false }));
    g.add(mesh(new THREE.PlaneGeometry(200, 30), mat('#3f8fc4', { roughness: 0.3 }), { pos: [0, 0.01, -25], rot: [-Math.PI / 2, 0, 0], shadow: false }));
    const umbrella = new THREE.Group(); umbrella.position.set(-3.5, 0, -1.8); g.add(umbrella);
    umbrella.add(mesh(new THREE.CylinderGeometry(0.03, 0.03, 2.2, 10), mat('#dddddd'), { pos: [0, 1.1, 0] }));
    umbrella.add(mesh(new THREE.CylinderGeometry(0, 1.2, 0.4, 16), mat('#e0533f'), { pos: [0, 2.2, 0] }));
  }
```

For a larger set, write a separate function, the way `buildLab(g)` is.

The last `else` branch is the room, so a name that slips through without a branch shows the room instead of failing.

**Tips:**
- **Keep the middle clear.** Characters stand between `x = −1.9` and `1.9`, and `z = −0.6` and `0.6`. Props belong behind them (`z` below about −1.2) or off to the sides (`x` beyond about ±3.5).
- **Fill the space around the characters.** Wide shots see about ±7 m left and right at the back. Over-the-shoulder shots look sideways across the set, and low shots look up. If an indoor set has no side walls, these shots see past the end of the set, so use `sideWalls()` as the room and lab do.
- **Lighting:** the sun shines from the front left (`(-4, 8, 6)`). The light color is chosen by set name near the top of `buildSet`. A set that needs different light can change it there.
- **Glowing things** such as screens, windows and lamps use `basicMat()`, so they don't darken in shadow.

## Adding a hat

As an example, here's how the `beanie` was added. (Shortened: the real one is a little taller and has a pompom.)

**1. `server.py`**: add the name to `HATS`:

```python
HATS = ["none", "cap", "top", "bow", "beanie"]
```

If people might write it differently, add the other spelling to the small table of hat aliases in `make_character()` (`"tophat": "top"` is one).

**2. `web/movie.js`**: in `makeCharacter()`, near the end, the hats are an `if (c.hat === ...)` chain. Shapes are added to the `head` group:

```js
  } else if (c.hat === 'beanie') {
    const bm = mat(shade(c.color, 0.6).getStyle());
    head.add(mesh(new THREE.SphereGeometry(0.31, 28, 14, 0, Math.PI * 2, 0, Math.PI * 0.36), bm, { pos: [0, 0.27, 0] }));  // crown
    const band = mat(shade(c.color, 0.6).getStyle()); band.side = THREE.DoubleSide;  // open shape: show both sides
    head.add(mesh(new THREE.CylinderGeometry(0.285, 0.285, 0.07, 28, 1, true), band, { pos: [0, 0.45, 0] }));  // band
  }
```

`shade(color, f)` darkens a color: `0.6` is 60% as bright. Open shapes such as brims and open cylinders need `side: THREE.DoubleSide`, or their inside is invisible.

**The head's coordinates.** Hat shapes go in the head group, whose origin is at the neck. It turns, nods and tilts with the head:

| Part | Position (x, y, z) | Size |
|---|---|---|
| Head | center `(0, 0.24, 0)` | radius 0.27, stretched to 0.29 tall; the top is at `y ≈ 0.53` |
| Eyes | `(±0.095, 0.31, 0.225)` | radius 0.058 |
| Eyebrows | `(±0.095, 0.395, 0.245)` | |
| Ears | `(±0.27, 0.23, 0)` | |
| Hairline at the front | `y ≈ 0.42` | |
| Hair | a shell of radius 0.285 to 0.33 over the top and back | |

Keep hats above `y ≈ 0.42` at the front so they don't cover the eyebrows. Hair is drawn under every hat, so a hat should reach at least radius 0.29 where it meets the head, or the hair shows through.

## Adding an outfit

**1. `server.py`**: add the name to `OUTFITS`, and any other spellings to the outfit aliases in `make_character()` (`"robe": "robes"` is one):

```python
OUTFITS = ["normal", "robes", "suit"]
```

**2. `web/movie.js`**: the body is built at the start of `makeCharacter()`. Two flags are worked out there, and the robe shows how to use them:

```js
  const female = c.sex === 'f', robes = c.outfit === 'robes';
```

The body is made of these parts, all in the `torso` group:

| Part | Shape and position | Notes |
|---|---|---|
| Legs | two capsules, radius 0.095, at `(±0.13, 0.36, 0)` | Dark trousers. The robe leaves them out. |
| Shoes | two boxes at `(±0.13, 0.045, 0.05)` | |
| Body | capsule, radius 0.3, at `(0, 1.0, 0)`, squashed front-to-back to 0.78 | In the outfit color (`body` material) |
| Neck | cylinder at `(0, 1.42, 0)` | Skin color |
| Arms | shoulder groups at `(±0.37, 1.26, 0)` (±0.34 for F), with upper arm, elbow group, forearm and hand | The sleeves use the `body` material |
| Robe | cylinder, radius 0.27 at the top and 0.37 at the hem, 0.92 tall, at `(0, 0.52, 0)` | Only when `robes` |

For a new outfit, add a flag next to `robes`, skip any parts it replaces, and add its own shapes. For example, a suit could add a white shirt front and a tie as thin boxes on the chest (`z ≈ 0.24`, which is the front of the squashed body). Things attached to the arms move with them: add them to the shoulder group `sh` or the elbow group `el` inside the arm loop.

Remember the `female` flag: F characters have a body 0.9 as wide and shoulders at ±0.34, so outfit parts should use the same scale.

## Adding a gesture

As an example, here's how `bow` was added.

**1. `server.py`**: add the name and its length in seconds to `GESTURE_LEN`. This is the only list of gestures: the parser checks names against it, and `movie.js` gets the lengths from the plan.

```python
GESTURE_LEN = {..., "sad": 2.4, "bow": 1.8}
```

Names are matched after lowercasing and removing spaces, `_` and `-`, so `[Thumbs Up]` finds `thumbsup`. Every gesture can be done by several characters at once (`[bow ALL]`) with no extra work.

**2. `web/movie.js`**: add its pose to `gesturePose()`:

```js
    case 'bow': p.torsoX = 0.45; p.headX = 0.25; p.rShx = 0.2; p.lShx = 0.2; break;
```

A gesture returns **offsets** from the resting pose. Talkies eases them in over the first 0.3 s and out over the last 0.35 s, so a gesture only needs to describe its full-strength pose. `t` is the time in seconds since the gesture began; use it for anything that moves, such as `Math.sin(t * 11)` for a quick back-and-forth.

| Key | Moves | Positive means | Example |
|---|---|---|---|
| `rShx`, `lShx` | Right/left shoulder, forward and back | Arm swings back (negative raises it forward) | `point`: `rShx: -1.45` |
| `rShz`, `lShz` | Right/left shoulder, out to the side | Arm lifts outward | `armsup`: `rShz: 2.7` |
| `rEl`, `lEl` | Right/left elbow bend | Forearm straightens (negative bends it up) | `think`: `rEl: -2.3` |
| `rElz`, `lElz` | Right/left forearm, sideways | Swings the forearm sideways | `wave`: `rElz: 0.35*sin(t*13)` |
| `headX` | Head nod | Head tips down | `nod`, `sad` |
| `headY` | Head turn | Turns the head to one side (negative: the other) | `shake` |
| `headZ` | Head tilt | Tilts the head toward one shoulder (negative: the other) | `shrug`, `think` |
| `torsoX` | Lean | Leans forward | `facepalm` |
| `torsoY` | Body turn | Turns the body to one side (negative: the other) | `point` |
| `lift` | Shoulders up | Shoulders rise (meters) | `shrug`: `0.04` |
| `browUp` | Eyebrows | Raised | `shrug`, `armsup`, `laugh` |
| `thumb` | Thumb | Shows the thumb (0 to 1) | `thumbsup` |
| `away` | Looking | Turns head and eyes from whoever they're talking to, toward the audience (0 to 1) | `sad` |
| `eyesDown` | Eyes | Looks down (0 to 1) | `sad` |
| `mouthOpen` | Mouth | Opens the mouth (0 to 1), even when not speaking; speech opens it further if louder | `laugh` |
| `squint` | Eyes | Narrows the eyes (0 to 1) | `laugh` |

Angles are in radians: 0.5 is about 30°, and 1.57 is a right angle. When unsure of a direction, render a frame with each sign and look.

To add a **new kind of movement** (a new key), add it to the pose in `poseAt()` with its resting value, then use it in `renderAt()`, where the character's parts are moved. `thumb` and `eyesDown` are good examples to copy.

## Adding color names

Color names live only in `server.py`, which turns them into hex codes before `movie.js` sees them:

| Table | Used by |
|---|---|
| `STANDARD_COLORS` | `OutfitColor`, `CapColor`, `BowColor` |
| `SKIN_COLORS` | `Skin` |
| `HAIR_COLORS` | `Hair` |

Add a line such as `"mint": "#98d8b0"` to the right table. Names are lowercase. List the new names in Manual.md too.

## Adding a camera shot

**1. `server.py`**: add the shot word to `SHOTS`, and any other spellings to `SHOT_ALIASES`. If the shot needs a character, add it to the list in `fill_targets()` that fills in a missing name (`CLOSE`, `LOW`, `OVER`). A missing name becomes the speaker (or, for a shot on its own line, the next speaker), except for `OVER`, which uses `listener_near()` to guess who the speaker is talking to (the rule is in the manual under "Who someone is talking to").

**2. `web/movie.js`**: add a branch to `shotCamera(s, t)`. It sets the camera position, the point it looks at, and the vertical field of view in degrees:

```js
    case 'FEET':
      pos = ch.root.position.clone().add(facing(ch).multiplyScalar(1.6)).add(v3(0, 0.25, 0));
      look = ch.root.position.clone().add(v3(0, 0.2, 0)); fov = 32; break;
```

Useful values there: `ch` is the named character, `headPos(ch)` is the middle of their head, `facing(ch)` is the direction they face, `mid` is the middle of the cast, and `width` is how far apart the outermost characters stand. Every shot creeps slowly forward over time; that's applied afterward, so a new shot gets it automatically.

## Before you share a change

- [ ] The new name is in `server.py`, and a misspelling gives a helpful error.
- [ ] The automatic tests pass: `python3 -m unittest discover tests`.
- [ ] It looks right in `--style toon` too.
- [ ] It looks right from the wide, close-up, over-the-shoulder and low shots.
- [ ] [Manual.md](Manual.md) and the help table in `web/index.html` list it.
- [ ] `examples/` still render: `python3 talkies.py examples/the_spec.txt`.
