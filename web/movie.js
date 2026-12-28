// Copyright (c) 2026 Geoffrey Horton
// SPDX-License-Identifier: MIT
import * as THREE from 'three';

// ------------------------------------------------------------------ setup
let W = 1280, H = 720;  // picture size; each movie can set its own
export const canvas = document.getElementById('stage');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
renderer.setSize(W, H, false);
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMappingExposure = 1.05;

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(38, W / H, 0.05, 200);

// ------------------------------------------------------------------ helpers
// ---- cartoon ("toon") style: flat colors, no shading or shadows, ink outlines
let TOON = false;
const INK_COLOR = 0x15151a, INK_WIDTH = 0.014;
// How far forward the head's surface is at (x, y): the head is a sphere of radius 0.27 at
// (0, 0.24, 0), scaled (1, 1.08, 0.95). Eyebrows sit on it instead of floating in front.
const foreheadZ = (x, y) => 0.27 * 0.95 * Math.sqrt(Math.max(1 - (x / 0.27) ** 2 - ((y - 0.24) / (0.27 * 1.08)) ** 2, 0));
const CAP_TILT = 0.42;      // how far a baseball cap is tipped back (radians)
const CAP_BROW_TOP = 0.425; // under a cap, eyebrows rise no higher than this, just below the brim
const inkMats = {};
function inkMat(width) {  // black shell pushed out along the normals; only its inside shows
  if (!inkMats[width]) {
    const m = new THREE.MeshBasicMaterial({ color: INK_COLOR, side: THREE.BackSide });
    m.onBeforeCompile = (sh) => {
      sh.vertexShader = sh.vertexShader.replace('#include <begin_vertex>',
        `vec3 transformed = position + normalize(normal) * ${width.toFixed(4)};`);
    };
    m.customProgramCacheKey = () => 'ink' + width;
    inkMats[width] = m;
  }
  return inkMats[width];
}
const mat = (color, opts = {}) => TOON
  ? new THREE.MeshBasicMaterial({ color, side: opts.side ?? THREE.FrontSide })  // its exact color, unlit
  : new THREE.MeshStandardMaterial({ color, roughness: 0.75, metalness: 0, ...opts });
function mesh(geo, material, { pos, rot, scale, shadow = true, outline } = {}) {
  const m = new THREE.Mesh(geo, material);
  if (pos) m.position.set(...pos);
  if (rot) m.rotation.set(...rot);
  if (scale) m.scale.set(...scale);
  m.castShadow = shadow; m.receiveShadow = true;
  // In toon style, solid things (those that cast shadows, unless `outline` says otherwise) get an outline.
  const width = outline === undefined || outline === true ? INK_WIDTH : outline;
  if (TOON && width && (outline !== undefined ? outline : shadow)) {
    const ink = new THREE.Mesh(geo, inkMat(width));
    ink.castShadow = false; ink.receiveShadow = false;
    m.add(ink);
  }
  return m;
}
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const smooth = (x) => { x = clamp(x, 0, 1); return x * x * (3 - 2 * x); };
const lerp = (a, b, k) => a + (b - a) * k;
function shade(hex, f) { const c = new THREE.Color(hex); c.multiplyScalar(f); return c; }

// ------------------------------------------------------------------ sets
let setGroup = null;
function buildSet(name) {
  if (setGroup) scene.remove(setGroup);
  setGroup = new THREE.Group();
  scene.add(setGroup);
  const g = setGroup;

  const hemi = new THREE.HemisphereLight(0xffffff, 0x8a7f74, 1.6);
  const sun = new THREE.DirectionalLight(name === 'lab' ? 0xf2f6ff : 0xfff2e0, 2.6);
  sun.position.set(-4, 8, 6);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -8, right: 8, top: 8, bottom: -4, near: 1, far: 30 });
  sun.shadow.bias = -0.0005;
  sun.shadow.radius = 4;
  const fill = new THREE.DirectionalLight(0xdfe8ff, 0.8);
  fill.position.set(5, 3, 6);
  g.add(hemi, sun, fill);

  if (name === 'park') {
    scene.background = new THREE.Color('#9fd3f5');
    scene.fog = new THREE.Fog('#bfe3f7', 18, 60);
    g.add(mesh(new THREE.CircleGeometry(80, 48), mat('#7cb862'), { rot: [-Math.PI / 2, 0, 0], shadow: false }));
    g.add(mesh(new THREE.PlaneGeometry(2.2, 40), mat('#d8c9a3'), { pos: [0, 0.005, -10], rot: [-Math.PI / 2, 0, 0], shadow: false }));
    const trunk = mat('#7a5534'), leaf = mat('#4f9a45', { flatShading: true }), leaf2 = mat('#3f8a3a', { flatShading: true });
    const trees = [[-5, -5, 1.2], [-2.8, -9, 1.0], [3.6, -6, 1.3], [6.5, -3, 1.0], [-7.5, -1.5, 0.9], [1.5, -13, 1.4], [8, -10, 1.2], [-9, -9, 1.3]];
    trees.forEach(([x, z, s], i) => {
      const t = new THREE.Group();
      t.add(mesh(new THREE.CylinderGeometry(0.15, 0.22, 2.2, 8), trunk, { pos: [0, 1.1, 0] }));
      t.add(mesh(new THREE.IcosahedronGeometry(1.2, 0), i % 2 ? leaf : leaf2, { pos: [0, 2.8, 0] }));
      t.add(mesh(new THREE.IcosahedronGeometry(0.9, 0), i % 2 ? leaf2 : leaf, { pos: [0.5, 3.4, 0.2] }));
      t.position.set(x, 0, z); t.scale.setScalar(s); t.rotation.y = i;
      g.add(t);
    });
    // bench
    const wood = mat('#a0683a'), iron = mat('#333');
    const bench = new THREE.Group();
    bench.add(mesh(new THREE.BoxGeometry(2, 0.08, 0.5), wood, { pos: [0, 0.48, 0] }));
    bench.add(mesh(new THREE.BoxGeometry(2, 0.4, 0.06), wood, { pos: [0, 0.8, -0.24] }));
    [-0.9, 0.9].forEach(x => bench.add(mesh(new THREE.BoxGeometry(0.06, 0.48, 0.5), iron, { pos: [x, 0.24, 0] })));
    bench.position.set(-3.6, 0, -2.2); bench.rotation.y = 0.3;
    g.add(bench);
    const cloud = mat('#ffffff', { roughness: 1 });
    [[-12, 12, -40], [10, 14, -45], [25, 11, -50]].forEach(([x, y, z]) => {
      const c = new THREE.Group();
      [[0, 0, 0, 3], [2.8, -0.5, 0, 2.2], [-2.8, -0.6, 0, 2.2]].forEach(([a, b, d, r]) =>
        c.add(mesh(new THREE.SphereGeometry(r, 16, 12), cloud, { pos: [a, b, d], shadow: false })));
      c.position.set(x, y, z); g.add(c);
    });
  } else if (name === 'beach') {
    scene.background = new THREE.Color('#a8dcf7');
    scene.fog = null;
    g.add(mesh(new THREE.CircleGeometry(80, 64), mat('#e8d3a0'), { rot: [-Math.PI / 2, 0, 0], shadow: false }));  // sand
    g.add(mesh(new THREE.PlaneGeometry(200, 30), mat('#3f8fc4', { roughness: 0.3 }), { pos: [0, 0.01, -25], rot: [-Math.PI / 2, 0, 0], shadow: false }));  // sea
    const umbrella = new THREE.Group(); umbrella.position.set(-3.5, 0, -1.8); g.add(umbrella);
    umbrella.add(mesh(new THREE.CylinderGeometry(0.03, 0.03, 2.2, 10), mat('#dddddd'), { pos: [0, 1.1, 0] }));
    umbrella.add(mesh(new THREE.CylinderGeometry(0, 1.2, 0.4, 16), mat('#e0533f'), { pos: [0, 2.2, 0] }));
    g.add(mesh(new THREE.PlaneGeometry(0.9, 1.8), mat('#3f9fd8', { roughness: 0.95 }), { pos: [-3.1, 0.006, -1.2], rot: [-Math.PI / 2, 0, 0.4], shadow: false }));  // towel
    g.add(mesh(new THREE.SphereGeometry(0.2, 20, 14), mat('#f0c93c', { roughness: 0.4 }), { pos: [3.4, 0.2, -1.5] }));  // ball
  } else if (name === 'lab') {
    buildLab(g);
  } else {
    scene.background = new THREE.Color('#2b2a33');
    scene.fog = null;
    g.add(mesh(new THREE.PlaneGeometry(20, 14), mat('#b98a5e', { roughness: 0.6 }), { rot: [-Math.PI / 2, 0, 0], pos: [0, 0, 2], shadow: false }));
    for (let i = -10; i <= 10; i += 0.6) // floorboard lines
      g.add(mesh(new THREE.PlaneGeometry(0.012, 14), mat('#9c7048'), { rot: [-Math.PI / 2, 0, 0], pos: [i, 0.002, 2], shadow: false }));
    const wallM = mat('#e9dcc4');
    g.add(mesh(new THREE.PlaneGeometry(20, 7), wallM, { pos: [0, 3.5, -2.6], shadow: false }));
    sideWalls(g, wallM, mat('#f5f0e6'));
    g.add(mesh(new THREE.BoxGeometry(20, 0.18, 0.05), mat('#f5f0e6'), { pos: [0, 0.09, -2.57] }));
    // window
    const win = new THREE.Group();
    win.add(mesh(new THREE.PlaneGeometry(2.2, 1.6), new THREE.MeshBasicMaterial({ color: '#bfe4ff' }), { shadow: false }));
    const frameM = mat('#ffffff');
    [[0, 0.82, 2.4, 0.08], [0, -0.82, 2.4, 0.08], [0, 0, 0.06, 1.6], [0, 0, 2.2, 0.05]].forEach(([x, y, w, h]) =>
      win.add(mesh(new THREE.BoxGeometry(w, h, 0.06), frameM, { pos: [x, y, 0.03] })));
    [-1.17, 1.17].forEach(x => win.add(mesh(new THREE.BoxGeometry(0.08, 1.72, 0.06), frameM, { pos: [x, 0, 0.03] })));
    win.position.set(2.6, 2.3, -2.58); g.add(win);
    // picture
    const pic = new THREE.Group();
    pic.add(mesh(new THREE.BoxGeometry(1.1, 0.8, 0.04), mat('#5a3d2b')));
    pic.add(mesh(new THREE.PlaneGeometry(0.95, 0.65), mat('#6aa7c9'), { pos: [0, 0, 0.025], shadow: false }));
    pic.add(mesh(new THREE.CircleGeometry(0.12, 20), mat('#ffd34d'), { pos: [0.25, 0.15, 0.03], shadow: false }));
    pic.add(mesh(new THREE.PlaneGeometry(0.95, 0.25), mat('#5b9b52'), { pos: [0, -0.2, 0.03], shadow: false }));
    pic.position.set(-2.2, 2.4, -2.56); g.add(pic);
    // plant
    const plant = new THREE.Group();
    plant.add(mesh(new THREE.CylinderGeometry(0.28, 0.2, 0.5, 16), mat('#c4673f'), { pos: [0, 0.25, 0] }));
    const lf = mat('#4c9a4a', { flatShading: true });
    [[0, 0.85, 0, 0.42], [0.25, 1.15, 0.05, 0.3], [-0.22, 1.1, -0.05, 0.32], [0, 1.4, 0, 0.25]].forEach(([x, y, z, r]) =>
      plant.add(mesh(new THREE.IcosahedronGeometry(r, 0), lf, { pos: [x, y, z] })));
    plant.position.set(-4.2, 0, -1.6); g.add(plant);
    // lamp
    const lamp = new THREE.Group();
    lamp.add(mesh(new THREE.CylinderGeometry(0.25, 0.25, 0.04, 20), mat('#333'), { pos: [0, 0.02, 0] }));
    lamp.add(mesh(new THREE.CylinderGeometry(0.025, 0.025, 1.6, 8), mat('#333'), { pos: [0, 0.8, 0] }));
    lamp.add(mesh(new THREE.CylinderGeometry(0.2, 0.35, 0.4, 20, 1, true), mat('#fff3d6', { emissive: '#ffcf80', emissiveIntensity: 0.4, side: THREE.DoubleSide }), { pos: [0, 1.7, 0] }));
    lamp.position.set(4.3, 0, -1.8); g.add(lamp);
    // rug
    g.add(mesh(new THREE.CircleGeometry(2.6, 48), mat('#7d4b6b'), { rot: [-Math.PI / 2, 0, 0], pos: [0, 0.004, 0.2], scale: [1.4, 1, 1], shadow: false }));
    g.add(mesh(new THREE.RingGeometry(2.3, 2.45, 48), mat('#d8b56a'), { rot: [-Math.PI / 2, 0, 0], pos: [0, 0.006, 0.2], scale: [1.4, 1, 1], shadow: false }));
  }
}

// Left and right walls, so cameras looking across the room don't see past the set.
function sideWalls(g, wallM, baseM, stripeM) {
  for (const sx of [-1, 1]) {
    const x = sx * 7.0;
    g.add(mesh(new THREE.PlaneGeometry(11.2, 7), wallM, { pos: [x, 3.5, 3.0], rot: [0, -sx * Math.PI / 2, 0], shadow: false }));
    g.add(mesh(new THREE.BoxGeometry(0.05, 0.18, 11.2), baseM, { pos: [x - sx * 0.025, 0.09, 3.0] }));
    if (stripeM) g.add(mesh(new THREE.BoxGeometry(0.02, 0.1, 11.2), stripeM, { pos: [x - sx * 0.01, 1.05, 3.0] }));
  }
}

// ---- computer lab
let seed = 12345;
const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
const basicMat = (color) => new THREE.MeshBasicMaterial({ color });
function grp(parent, pos = [0, 0, 0], rot = [0, 0, 0]) {
  const o = new THREE.Group(); o.position.set(...pos); o.rotation.set(...rot); parent.add(o); return o;
}
const flat = (parent, w, h, m, pos, rot) => parent.add(mesh(new THREE.PlaneGeometry(w, h), m, { pos, rot, shadow: false }));
function outline(parent, cx, cy, w, h, m, t = 0.02, z = 0.022) {
  flat(parent, w, t, m, [cx, cy + h / 2, z]); flat(parent, w, t, m, [cx, cy - h / 2, z]);
  flat(parent, t, h, m, [cx - w / 2, cy, z]); flat(parent, t, h, m, [cx + w / 2, cy, z]);
}
function buildLab(g) {
  seed = 12345;
  scene.background = new THREE.Color('#dfe6ee'); scene.fog = null;
  const PI = Math.PI, B = (w, h, d) => new THREE.BoxGeometry(w, h, d);
  flat(g, 20, 14, mat('#bcc2ca', { roughness: 0.45 }), [0, 0, 2], [-PI / 2, 0, 0]);
  const grout = mat('#aeb3ba');
  for (let i = -16; i <= 16; i++) flat(g, 0.015, 14, grout, [i * 0.6, 0.002, 2], [-PI / 2, 0, 0]);
  for (let j = 0; j < 20; j++) flat(g, 20, 0.015, grout, [0, 0.002, -2.6 + j * 0.6], [-PI / 2, 0, 0]);
  flat(g, 20, 7, mat('#dde4ec'), [0, 3.5, -2.6]);
  g.add(mesh(B(20, 0.1, 0.02), mat('#4f78a8'), { pos: [0, 1.05, -2.59] }));
  g.add(mesh(B(20, 0.18, 0.05), mat('#9aa3ad'), { pos: [0, 0.09, -2.57] }));
  sideWalls(g, mat('#dde4ec'), mat('#9aa3ad'), mat('#4f78a8'));
  const topM = mat('#e9e4da', { roughness: 0.4 }), legM = mat('#5b6068', { roughness: 0.5 }), dark = mat('#1d2127', { roughness: 0.4 });
  const keyM = mat('#d4d7dc'), towerM = mat('#23272e', { roughness: 0.5 }), chairM = mat('#2f4a73');
  const screenM = basicMat('#0d1117');
  const codeCols = ['#7ee787', '#79c0ff', '#e6edf3', '#ffa657', '#d2a8ff'];
  const codeM = Object.fromEntries(codeCols.map(c => [c, basicMat(c)]));
  for (const dx of [-3.6, 0, 3.6]) {
    const desk = grp(g, [dx, 0, -2.0]);
    desk.add(mesh(B(3.0, 0.05, 0.75), topM, { pos: [0, 0.75, 0] }));
    for (const sx of [-1.42, 1.42]) desk.add(mesh(B(0.05, 0.73, 0.7), legM, { pos: [sx, 0.365, 0] }));
    desk.add(mesh(B(2.9, 0.45, 0.02), legM, { pos: [0, 0.5, -0.33] }));
    desk.add(mesh(B(0.2, 0.44, 0.45), towerM, { pos: [1.15, 0.22, 0.05] }));
    for (const mx of [-0.7, 0.7]) {
      const mon = grp(desk, [mx, 0.775, -0.12]);
      mon.add(mesh(B(0.22, 0.015, 0.16), dark, { pos: [0, 0.008, 0] }));
      mon.add(mesh(B(0.04, 0.22, 0.04), dark, { pos: [0, 0.12, -0.03] }));
      mon.add(mesh(B(0.66, 0.42, 0.035), dark, { pos: [0, 0.43, 0] }));
      flat(mon, 0.6, 0.36, screenM, [0, 0.43, 0.0185]);
      for (let k = 0; k < 7; k++) {
        const w = 0.08 + rnd() * 0.32;
        const indent = Math.floor(rnd() * 3) * 0.04;
        const col = codeCols[Math.floor(rnd() * codeCols.length)];
        flat(mon, w, 0.018, codeM[col], [-0.27 + indent + w / 2, 0.58 - k * 0.045, 0.0195]);
      }
      desk.add(mesh(B(0.44, 0.02, 0.15), keyM, { pos: [mx, 0.785, 0.15] }));
      desk.add(mesh(B(0.06, 0.02, 0.1), keyM, { pos: [mx + 0.32, 0.785, 0.15] }));
      const ch = grp(g, [dx + mx, 0, -1.3], [0, (rnd() - 0.5) * 0.8, 0]);
      ch.add(mesh(new THREE.CylinderGeometry(0.28, 0.28, 0.03, 5), dark, { pos: [0, 0.06, 0] }));
      ch.add(mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.4, 10), legM, { pos: [0, 0.27, 0] }));
      ch.add(mesh(B(0.46, 0.07, 0.44), chairM, { pos: [0, 0.5, 0] }));
      ch.add(mesh(B(0.04, 0.3, 0.03), dark, { pos: [0, 0.62, 0.2] }));
      ch.add(mesh(B(0.44, 0.5, 0.06), chairM, { pos: [0, 0.85, 0.22], rot: [-0.1, 0, 0] }));
    }
  }
  const wb = grp(g, [0, 2.3, -2.57]);
  wb.add(mesh(B(2.7, 1.2, 0.04), mat('#b8bec6', { roughness: 0.35 })));
  flat(wb, 2.6, 1.1, mat('#fbfbf8', { roughness: 0.25 }), [0, 0, 0.021]);
  const blue = basicMat('#2f6fd6'), black = basicMat('#2a2a2a'), red = basicMat('#d64545');
  for (const bx of [-0.8, 0, 0.8]) outline(wb, bx, 0.18, 0.45, 0.25, blue);
  for (const ax of [-0.4, 0.4]) flat(wb, 0.3, 0.015, black, [ax, 0.18, 0.022]);
  for (let k = 0; k < 3; k++) {
    const w = 0.4 + rnd() * 0.8;
    flat(wb, w, 0.02, k === 0 ? red : black, [-1.1 + w / 2, -0.18 - k * 0.11, 0.022]);
  }
  wb.add(mesh(B(1.0, 0.04, 0.08), mat('#9aa3ad'), { pos: [0, -0.6, 0.04] }));
  const clk = grp(g, [-2.7, 2.6, -2.58]);
  clk.add(mesh(new THREE.CircleGeometry(0.25, 40), mat('#ffffff', { roughness: 0.3 }), { pos: [0, 0, 0.01], shadow: false }));
  clk.add(mesh(new THREE.RingGeometry(0.24, 0.28, 40), mat('#2a2d33'), { pos: [0, 0, 0.012], shadow: false }));
  for (const [ang, ln] of [[0, 0.17], [-2.1, 0.12]]) {
    const hand = grp(clk, [0, 0, 0.015], [0, 0, ang]);
    flat(hand, 0.02, ln, mat('#2a2d33'), [0, ln / 2, 0]);
  }
  const pst = grp(g, [2.9, 2.45, -2.58]);
  flat(pst, 0.8, 1.05, mat('#1f3b57'), [0, 0, 0.005]);
  pst.add(mesh(new THREE.CircleGeometry(0.3, 3), mat('#e8eef5'), { pos: [0, -0.05, 0.01], rot: [0, 0, PI / 2], shadow: false }));
  pst.add(mesh(new THREE.CircleGeometry(0.08, 24), mat('#ffb347'), { pos: [0.22, 0.3, 0.01], shadow: false }));
  flat(pst, 0.6, 0.06, mat('#ffffff'), [0, -0.38, 0.01]);
  const rk = grp(g, [5.0, 0, -2.0]);
  rk.add(mesh(B(0.7, 2.0, 0.75), mat('#1b1e23', { roughness: 0.4 }), { pos: [0, 1.0, 0] }));
  const unitM = mat('#2b3038', { roughness: 0.4 }), led = { '#3ddc84': basicMat('#3ddc84'), '#ffb000': basicMat('#ffb000') };
  for (let k = 0; k < 8; k++) {
    const y = 0.3 + k * 0.2;
    flat(rk, 0.6, 0.15, unitM, [0, y, 0.38]);
    for (let q = 0; q < 3; q++) flat(rk, 0.025, 0.025, led[rnd() < 0.75 ? '#3ddc84' : '#ffb000'], [-0.25 + q * 0.05, y, 0.381]);
  }
}

// ------------------------------------------------------------------ characters
// The cast stands on an arc, everyone facing its center: [radius in meters, each one's angle in degrees].
const ARCS = { 1: [0, [0]], 2: [1.12, [-70, 70]], 3: [1.6, [-70, 0, 70]], 4: [2.3, [-52.5, -17.5, 17.5, 52.5]] };

// { x, z, turn } for each of n characters, left to right. The arc is centered on z = 0, front to back.
function places(n) {
  const [radius, degrees] = ARCS[n], angles = degrees.map(d => d * Math.PI / 180), cs = angles.map(Math.cos);
  const zc = radius * (Math.max(...cs) + Math.min(...cs)) / 2;
  return angles.map((a, i) => ({ x: radius * Math.sin(a), z: zc - radius * cs[i], turn: -a }));
}

function makeCharacter(c, { x, z, turn }) {
  const root = new THREE.Group();
  root.position.set(x, 0, z);
  root.rotation.y = turn;

  const body = mat(c.color), skin = mat(c.skin, { roughness: 0.6 }), dark = mat('#2c2f38');
  const female = c.sex === 'f', robes = c.outfit === 'robes';
  const torso = new THREE.Group(); root.add(torso);

  [-1, 1].forEach(s => {
    if (!robes) torso.add(mesh(new THREE.CapsuleGeometry(0.095, 0.5, 4, 12), dark, { pos: [s * 0.13, 0.36, 0] }));
    torso.add(mesh(new THREE.BoxGeometry(0.17, 0.09, 0.3), mat('#1b1b1f'), { pos: [s * 0.13, 0.045, 0.05] }));
  });
  torso.add(mesh(new THREE.CapsuleGeometry(0.3, 0.42, 6, 20), body, { pos: [0, 1.0, 0], scale: [female ? 0.9 : 1, 1, 0.78] }));
  if (robes)  // a long plain robe, flaring a little toward the hem
    torso.add(mesh(new THREE.CylinderGeometry(0.27, 0.37, 0.92, 32), body, { pos: [0, 0.52, 0], scale: [female ? 0.9 : 1, 1, 0.84] }));
  torso.add(mesh(new THREE.CylinderGeometry(0.07, 0.08, 0.14, 12), skin, { pos: [0, 1.42, 0] }));

  // arms: shoulder -> elbow -> hand
  const arms = {};
  let thumb = null;
  [['r', -1], ['l', 1]].forEach(([k, s]) => {
    const sh = new THREE.Group(); sh.position.set(s * (female ? 0.34 : 0.37), 1.26, 0);
    sh.add(mesh(new THREE.SphereGeometry(0.1, 14, 10), body));
    sh.add(mesh(new THREE.CapsuleGeometry(0.075, 0.2, 4, 10), body, { pos: [0, -0.15, 0] }));
    const el = new THREE.Group(); el.position.set(0, -0.3, 0); sh.add(el);
    el.add(mesh(new THREE.CapsuleGeometry(0.065, 0.18, 4, 10), body, { pos: [0, -0.13, 0] }));
    el.add(mesh(new THREE.SphereGeometry(0.085, 14, 10), skin, { pos: [0, -0.3, 0] }));
    if (k === 'r') {  // a thumb that only shows during (thumbsup)
      thumb = mesh(new THREE.CapsuleGeometry(0.032, 0.07, 4, 8), skin, { pos: [0, -0.3, 0.09], rot: [Math.PI / 2, 0, 0] });
      thumb.visible = false;
      el.add(thumb);
    }
    torso.add(sh);
    arms[k] = { sh, el, s };
  });

  // head
  const head = new THREE.Group(); head.position.set(0, 1.46, 0); torso.add(head);
  head.add(mesh(new THREE.SphereGeometry(0.27, 28, 20), skin, { pos: [0, 0.24, 0], scale: [1, 1.08, 0.95] }));
  head.add(mesh(new THREE.SphereGeometry(0.045, 12, 8), mat(shade(c.skin, 0.9).getStyle()), { pos: [0, 0.22, 0.26] }));
  [-1, 1].forEach(s => head.add(mesh(new THREE.SphereGeometry(0.055, 12, 8), skin, { pos: [s * 0.27, 0.23, 0], scale: [0.5, 1, 0.8] })));
  const eyes = [], pupils = [], brows = [];
  const white = mat('#ffffff', { roughness: 0.3 }), black = mat('#111111', { roughness: 0.2 });
  [-1, 1].forEach(s => {
    const e = new THREE.Group(); e.position.set(s * 0.095, 0.31, 0.225);
    e.add(mesh(new THREE.SphereGeometry(0.058, 16, 12), white, { shadow: false, outline: 0.006 }));
    const p = mesh(new THREE.SphereGeometry(0.03, 12, 8), black, { pos: [0, 0, 0.042], shadow: false });
    e.add(p); head.add(e); eyes.push(e); pupils.push(p);
    const b = mesh(new THREE.BoxGeometry(0.09, 0.018, 0.02), dark, { pos: [s * 0.095, 0.395, 0.245], shadow: false });
    head.add(b); brows.push(b);
  });
  const mouth = mesh(new THREE.SphereGeometry(0.065, 20, 12), mat('#4a1c1c', { roughness: 0.4 }), { pos: [0, 0.12, 0.235], shadow: false });
  mouth.scale.set(1, 0.12, 0.35);
  head.add(mouth);

  // hair / hats
  if (c.hair && c.hair !== 'none') {
    const hairM = mat(c.hair, { roughness: 0.8 });
    hairM.side = THREE.DoubleSide;
    head.add(mesh(new THREE.SphereGeometry(0.285, 24, 12, 0, Math.PI * 2, 0, Math.PI / 3), hairM, { pos: [0, 0.27, -0.03], scale: [1, 1.05, 0.98] }));
    if (female)  // chin-length bob, open at the face
      head.add(mesh(new THREE.SphereGeometry(0.3, 32, 16, Math.PI * 0.86, Math.PI * 1.28, 0, Math.PI * 0.66), hairM, { pos: [0, 0.25, -0.01], scale: [1.1, 1.12, 1.04] }));
    else  // short: covers the back of the head down to the ears
      head.add(mesh(new THREE.SphereGeometry(0.292, 24, 12, Math.PI * 0.95, Math.PI * 1.1, 0, Math.PI * 0.53), hairM, { pos: [0, 0.25, -0.02], scale: [1, 1.08, 0.98] }));
  }
  if (c.hat === 'cap') {
    const capM = mat(c.cap_color || shade(c.color, 0.7).getStyle());  // else a shade of the outfit
    const cap = grp(head, [0, 0.33, 0], [-CAP_TILT, 0, 0]);  // tipped back, so the brim clears the eyebrows
    cap.add(mesh(new THREE.SphereGeometry(0.29, 24, 12, 0, Math.PI * 2, 0, Math.PI / 2), capM));
    cap.add(mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.02, 24, 1, false, -Math.PI / 2, Math.PI), capM, { pos: [0, 0.01, 0.2], scale: [1, 1, 1.1] }));
  } else if (c.hat === 'top') {
    const hm = mat('#1d1d22');
    head.add(mesh(new THREE.CylinderGeometry(0.34, 0.34, 0.03, 24), hm, { pos: [0, 0.48, 0] }));
    head.add(mesh(new THREE.CylinderGeometry(0.2, 0.21, 0.34, 24), hm, { pos: [0, 0.66, 0] }));
    head.add(mesh(new THREE.CylinderGeometry(0.212, 0.212, 0.06, 24), mat(c.color), { pos: [0, 0.53, 0] }));
  } else if (c.hat === 'beanie') {  // knit cap: a crown, a turned-up band and a pompom, in shades of the outfit color
    const bm = mat(shade(c.color, 0.6).getStyle());
    head.add(mesh(new THREE.SphereGeometry(0.31, 28, 14, 0, Math.PI * 2, 0, Math.PI * 0.36), bm, { pos: [0, 0.27, 0], scale: [1, 1.15, 1] }));  // crown
    const band = mat(shade(c.color, 0.6).getStyle()); band.side = THREE.DoubleSide;  // open shape: show both sides
    head.add(mesh(new THREE.CylinderGeometry(0.285, 0.285, 0.07, 28, 1, true), band, { pos: [0, 0.45, 0] }));  // band
    head.add(mesh(new THREE.SphereGeometry(0.07, 16, 10), mat(shade(c.color, 0.95).getStyle()), { pos: [0, 0.66, 0] }));  // pompom
  } else if (c.hat === 'bow') {  // hair bow in the outfit color
    const bm = mat(c.bow_color || c.color, { roughness: 0.5 }), by = c.hair === 'none' ? 0.55 : 0.6;  // sits on the hair, or the bare head
    head.add(mesh(new THREE.ConeGeometry(0.08, 0.16, 12), bm, { pos: [0.1, by, -0.03], rot: [0, 0, Math.PI / 2] }));
    head.add(mesh(new THREE.ConeGeometry(0.08, 0.16, 12), bm, { pos: [-0.1, by, -0.03], rot: [0, 0, -Math.PI / 2] }));
    head.add(mesh(new THREE.SphereGeometry(0.045, 12, 8), bm, { pos: [0, by, -0.03] }));
  }

  scene.add(root);
  return { c, root, torso, head, arms, eyes, pupils, brows, mouth, thumb };
}

// ------------------------------------------------------------------ gestures
// Each returns pose offsets for phase p (0..1) and absolute time t within the gesture.
let GESTURE_LEN = {};  // set in server.py; comes with the plan
function gesturePose(name, t) {
  const len = GESTURE_LEN[name];
  if (!len || t < 0 || t > len) return null;
  const env = smooth(t / 0.3) * smooth((len - t) / 0.35);
  const p = {};
  switch (name) {
    case 'wave': p.rShz = 2.5; p.rShx = -0.3; p.rEl = -0.5; p.rElz = 0.35 * Math.sin(t * 13); break;
    case 'point': p.rShx = -1.45; p.rShz = 0.15; p.rEl = -0.1; p.torsoY = 0.12; p.headX = -0.05; break;
    case 'shrug': p.rShz = 0.55; p.lShz = 0.55; p.rEl = -1.3; p.lEl = -1.3; p.rShx = -0.2; p.lShx = -0.2; p.headZ = 0.18; p.lift = 0.04; p.browUp = 1; break;
    case 'nod': p.headX = 0.22 * Math.sin(t * 11) + 0.08; break;
    case 'shake': p.headY = 0.38 * Math.sin(t * 11); break;
    case 'facepalm': p.rShx = -1.75; p.rShz = -0.45; p.rEl = -2.15; p.headX = 0.32; p.torsoX = 0.08; break;
    case 'armsup': p.rShz = 2.7; p.lShz = 2.7; p.rEl = -0.2; p.lEl = -0.2; p.headX = -0.2; p.lift = 0.03; p.browUp = 1; break;
    case 'think':  // right hand under the chin, left forearm folded across the waist
      p.rShx = -1.13; p.rShz = -0.6; p.rEl = -1.19; p.rElz = -0.58; p.lShx = -0.73; p.lShz = -0.14; p.lEl = -0.16; p.lElz = -1.13;
      p.headZ = -0.15; p.headX = -0.08; break;
    case 'thumbsup':  // forearm forward, thumb up, a little pump and a nod
      p.rShx = -0.7 - 0.06 * Math.sin(t * 8); p.rShz = 0.15; p.rEl = -0.72; p.thumb = 1;
      p.headX = 0.06 + 0.06 * Math.sin(t * 8); p.browUp = 1; break;
    case 'bow':  // bend forward at the waist, head down, then back up
      p.torsoX = 0.45; p.headX = 0.25; p.rShx = 0.2; p.lShx = 0.2; break;
    case 'laugh': {  // head back and bobbing, shoulders shaking, mouth open, eyes squeezed
      const b = Math.sin(t * 15);
      p.headX = -0.2 + 0.07 * b; p.torsoX = -0.05 + 0.03 * b; p.lift = 0.02 * (1 + b); p.rShz = 0.2; p.lShz = 0.2;
      p.rEl = -0.7; p.lEl = -0.7; p.browUp = 1; p.mouthOpen = 0.6 + 0.3 * b; p.squint = 1; break;
    }
    case 'sad':  // head hangs low and shakes slowly, shoulders slump forward
      p.headX = 0.38; p.headY = 0.24 * Math.sin(t * 6.5); p.torsoX = 0.07; p.rShx = 0.08; p.lShx = 0.08; p.away = 1; p.eyesDown = 1; break;
  }
  p.weight = 1;  // how far in the gesture is (0 to 1), once eased in and out below
  for (const k in p) p[k] *= env;
  return p;
}

// ------------------------------------------------------------------ movie state
let movie = null;   // data from server + derived info
let cast = {};      // name -> character object

// Everyone who speaks a line: "who", and anyone speaking along "with" them.
const speakers = (line) => [line.who, ...(line.with || []).map(w => w.who)];

function prepare(data) {
  // clear old characters
  Object.values(cast).forEach(ch => scene.remove(ch.root));
  cast = {};
  TOON = data.style === 'toon';
  W = data.width || 1280; H = data.height || 720;
  GESTURE_LEN = data.gesture_len || {};
  renderer.setSize(W, H, false);
  camera.aspect = W / H; camera.updateProjectionMatrix();
  canvas.style.aspectRatio = `${W} / ${H}`;  // the previewer shows the movie's own shape
  renderer.toneMapping = TOON ? THREE.NoToneMapping : THREE.ACESFilmicToneMapping;
  renderer.shadowMap.enabled = !TOON;
  renderer.shadowMap.needsUpdate = true;
  buildSet(data.set);
  const n = data.characters.length;
  const spots = places(n);
  data.characters.forEach((c, i) => { cast[c.name] = makeCharacter(c, spots[i]); cast[c.name].index = i; });

  sizeOverlay();

  const lines = data.timeline.filter(e => e.type === 'line');
  // decide the camera for every moment: list of {start, shot, target, other}
  const shots = [];
  let mode = { shot: 'WIDE', target: '' };
  let auto = false, autoCount = 0;
  const names = data.characters.map(c => c.name);
  const otherOf = (who, idx) => {
    const speaks = (L) => speakers(L).find(x => x !== who);
    for (let j = idx; j < lines.length; j++) if (speaks(lines[j])) return speaks(lines[j]);
    for (let j = idx - 1; j >= 0; j--) if (speaks(lines[j])) return speaks(lines[j]);
    return names.find(x => x !== who) || who;
  };
  let lineIdx = 0;
  shots.push({ start: 0, shot: 'WIDE', target: '' });
  for (const e of data.timeline) {
    if (e.type === 'camera') {
      if (e.shot === 'AUTO') { auto = true; autoCount = 0; continue; }
      auto = false;
      if (e.target && !cast[e.target]) throw new Error(`Camera shot names "${e.target}", who has no lines.`);
      if (['CLOSE', 'OVER', 'LOW'].includes(e.shot) && !e.target) throw new Error(`[${e.shot}] needs a character name, e.g. [${e.shot} ${names[0]}]`);
      shots.push({ start: e.start, shot: e.shot, target: e.target, other: e.other || otherOf(e.target, lineIdx) });
    } else if (e.type === 'line') {
      if (auto) {
        const k = autoCount++;
        const prev = lineIdx > 0 ? speakers(lines[lineIdx - 1]).find(x => x !== e.who) : null;  // null: same speaker
        let s;
        if (k === 0 || (k % 5 === 4 && names.length > 1) || e.with) s = { shot: 'TWO', target: '' };
        else if (prev && k % 2 === 1) s = { shot: 'OVER', target: cast[e.to] ? e.to : prev, other: e.who };  // over whoever they're talking to
        else s = { shot: 'CLOSE', target: e.who };
        shots.push({ start: e.start, ...s });
      } else {
        // keep OVER shots pointed at whoever is talking now
        const cur = shots[shots.length - 1];
        const facing = speakers(e).filter(x => x !== cur.target);
        if (cur.shot === 'OVER' && facing.length && !facing.includes(cur.other))
          shots.push({ ...cur, start: e.start, other: facing[0] });
      }
      lineIdx++;
    }
  }
  // A shot chosen before anything happens (a line, pause or group gesture) is the opening shot:
  // it starts on the first frame instead of after the lead-in. With none, the movie opens WIDE.
  const first = data.timeline.find(e => e.type !== 'camera');
  for (const sh of shots.slice(1)) if (first && sh.start <= first.start) sh.start = 0;
  movie = { ...data, lines, shots };
  return movie;
}

const v3 = (x, y, z) => new THREE.Vector3(x, y, z);
function headPos(ch) { return ch.root.position.clone().add(v3(0, 1.72, 0)); }
function facing(ch) { const r = ch.root.rotation.y; return v3(Math.sin(r), 0, Math.cos(r)); }

// How far p is from the line between a and b, seen from above.
function offLine(p, a, b) {
  const dx = b.x - a.x, dz = b.z - a.z;
  const u = clamp(((p.x - a.x) * dx + (p.z - a.z) * dz) / (dx * dx + dz * dz || 1), 0, 1);
  return Math.hypot(p.x - a.x - u * dx, p.z - a.z - u * dz);
}

function shotCamera(s, t) {
  const all = Object.values(cast);
  const mid = all.reduce((a, ch) => a.add(ch.root.position), v3(0, 0, 0)).multiplyScalar(1 / all.length);
  const width = Math.max(...all.map(ch => ch.root.position.x)) - Math.min(...all.map(ch => ch.root.position.x));
  let pos, look, fov = 38;
  const ch = cast[s.target];
  switch (s.shot) {
    case 'TWO':
      pos = v3(mid.x, 1.55, 2.6 + width * 0.9); look = v3(mid.x, 1.2, 0); fov = 36; break;
    case 'CLOSE': {
      const h = headPos(ch), d = facing(ch).add(v3(0, 0, 1.2)).normalize();
      pos = h.clone().add(d.multiplyScalar(2.0)).add(v3(0, 0.02, 0)); look = h.clone().add(v3(0, -0.12, 0)); fov = 30; break;
    }
    case 'OVER': {
      const other = cast[s.other] && s.other !== s.target ? cast[s.other] : all.find(c => c !== ch) || ch;
      const a = headPos(ch), b = headPos(other);
      const v = b.clone().sub(a).normalize();
      let side = v3(0, 1, 0).cross(v).normalize();
      if (side.z < 0) side.negate();
      // Camera well out to the side so the listener's head frames the edge without covering the speaker
      // If someone else stands in the way there, try further out, then close in.
      const rest = all.filter(c => c !== ch && c !== other);
      for (const [bk, sk] of [[1.0, 1.0], [1.0, 1.5], [0.6, 0.6]]) {
        pos = a.clone().addScaledVector(v, -bk).addScaledVector(side, sk).add(v3(0, 0.1, 0));
        if (rest.every(c => offLine(c.root.position, pos, b) >= 0.55)) break;
      }
      look = b.clone().add(v3(0, -0.12, 0)).lerp(a.clone().add(v3(0, -0.12, 0)), 0.2); fov = 34; break;
    }
    case 'LOW': {
      const d = facing(ch).add(v3(0, 0, 0.6)).normalize();
      pos = ch.root.position.clone().add(d.multiplyScalar(2.8)).add(v3(0, 0.75, 0));
      look = headPos(ch).add(v3(0, -0.2, 0)); fov = 36; break;
    }
    case 'HIGH': {
      const c = ch ? ch.root.position : mid;
      pos = v3(c.x * 0.8, 5.2, 5.2); look = v3(c.x, 0.9, 0); fov = 36; break;
    }
    default: // WIDE
      pos = v3(mid.x, 1.75, 4.6 + width * 1.1); look = v3(mid.x, 1.05, 0); fov = 38;
  }
  // slow push-in during a shot, for a bit of life
  const k = Math.min(0.08, (t - s.start) * 0.008);
  pos.lerp(look, k);
  return { pos, look, fov };
}

function sample(arr, idx) {
  const i = Math.floor(idx), f = idx - i;
  const a = arr[clamp(i, 0, arr.length - 1)] ?? 0, b = arr[clamp(i + 1, 0, arr.length - 1)] ?? 0;
  return lerp(a, b, f);
}

// Draw the movie at time t (seconds). Stateless, so any frame can be drawn in any order.
// Which way a character is looking at time t, as a head turn: listeners look at the speaker, and
// the speaker at whoever [LOOK] or an OVER shot says, or else whoever spoke last.
function lookYaw(ch, curIdx, t) {
  const { lines } = movie, name = ch.c.name, cur = lines[curIdx];
  if (!cur) return 0;
  const target = (idx) => {
    const L = lines[idx];
    if (!L) return null;
    const group = speakers(L);
    if (!group.includes(name)) return L.who;
    if (L.to && cast[L.to]) return L.to;
    // whoever else spoke last, or will next; if possible, someone who isn't speaking along now
    const order = [...lines.slice(0, idx).reverse(), ...lines.slice(idx + 1)].flatMap(speakers);
    return order.find(x => !group.includes(x)) || Object.keys(cast).find(x => group.length > 1 && !group.includes(x))
      || [...order, ...group].find(x => x !== name) || null;
  };
  const yawTo = (who) => {
    if (!who || !cast[who]) return 0;
    const d = cast[who].root.position.clone().sub(ch.root.position);
    return clamp(Math.atan2(d.x, d.z + 0.0001) - ch.root.rotation.y, -1.2, 1.2) * 0.35;
  };
  // [LOOK]s partway through a line this character speaks
  const looksIn = (idx) => (lines[idx] && speakers(lines[idx]).includes(name) && lines[idx].looks) || [];
  const before = looksIn(curIdx - 1);
  let was = before.length ? before[before.length - 1].to : target(curIdx - 1), now = target(curIdx);
  let since = cur.start;
  for (const k of looksIn(curIdx)) if (k.start <= t) { was = now; now = k.to; since = k.start; }
  return lerp(yawTo(was), yawTo(now), smooth((t - since) / 0.45));
}

// Everything about how a character is posed at time t. `voice` has their mouth movements if they're
// speaking, in a line that began at `start`. The keys are the ones gesturePose() uses.
function poseAt(ch, voice, start, lookY, t) {
  const ph = ch.index * 1.7, { fps } = movie;  // ph: so characters don't all move in step
  const p = {
    headX: Math.sin(t * 0.9 + ph) * 0.03, headY: lookY, headZ: Math.sin(t * 0.7 + ph * 2) * 0.03,
    torsoX: 0, torsoY: lookY * 0.25, lift: 0,
    rShx: 0, rShz: 0, rEl: -0.15, rElz: 0, lShx: 0, lShz: 0, lEl: -0.15, lElz: 0,
    browUp: 0, thumb: 0, away: 0, eyesDown: 0, mouthOpen: 0, squint: 0,
  };
  // the latest gesture this character has started; each one replaces the one before
  let gest = null;
  for (const a of movie.actions || []) {
    if (a.start > t) break;
    if (a.who === ch.c.name) gest = a;
  }
  const g = (gest && gesturePose(gest.name, t - gest.start)) || {};
  if (voice) {
    p.headX -= sample(voice.mouth, (t - start) * fps) * 0.07;
    p.headZ += Math.sin(t * 3 + ph) * 0.03;
    // hands move with the words, but give way to a gesture so the two don't add up
    const calm = 1 - (g.weight || 0);
    const beat = sample(voice.mouth, (t - start) * fps - 3);
    p.rEl -= (0.5 + beat * 0.35) * calm; p.rShx -= (0.15 + beat * 0.1) * calm;
    p.lEl -= (0.3 + Math.sin(t * 2 + ph) * 0.1) * calm;
  }
  for (const k in g) if (k in p) p[k] += g[k];
  // turn from whoever they're looking at, toward the audience
  const awayY = clamp(-ch.root.rotation.y * 0.6, -0.7, 0.7);
  p.headY += (awayY - lookY) * p.away;
  p.torsoY += (awayY - lookY) * 0.25 * p.away;
  return p;
}

function renderAt(t) {
  if (!movie) return;
  const { lines, shots, fps } = movie;
  // who is talking / last talked
  let curIdx = -1;
  for (let i = 0; i < lines.length; i++) if (lines[i].start <= t) curIdx = i;
  const cur = lines[curIdx];

  for (const ch of Object.values(cast)) {
    // this character's mouth movements, if they're speaking now
    const voice = cur && t < cur.end ? [cur, ...(cur.with || [])].find(w => w.who === ch.c.name) : null;
    const lookY = lookYaw(ch, curIdx, t), pose = poseAt(ch, voice, cur && cur.start, lookY, t);
    const ph = ch.index * 1.7;
    ch.torso.scale.y = 1 + Math.sin(t * 2.1 + ph) * 0.006;  // breathing

    // ---- mouth: follows the voice; a laugh opens it, speaking or not
    let open = 0, wide = 0.5;
    if (voice) {
      const fi = (t - cur.start) * fps;
      open = sample(voice.mouth, fi); wide = sample(voice.wide, fi);
    }
    open = Math.max(open, pose.mouthOpen);
    ch.mouth.scale.set(0.85 + (wide - 0.5) * 0.45 - open * 0.15, 0.12 + open * 0.95, 0.35);

    // ---- body
    const { r, l } = ch.arms;
    // outward rotation sign depends on side (s): left side outward is +z, right side is -z
    r.sh.rotation.set(pose.rShx, 0, r.s * (0.1 + pose.rShz));
    r.el.rotation.set(pose.rEl, 0, r.s * pose.rElz);
    l.sh.rotation.set(pose.lShx, 0, l.s * (0.1 + pose.lShz));
    l.el.rotation.set(pose.lEl, 0, l.s * pose.lElz);
    r.sh.position.y = l.sh.position.y = 1.26 + pose.lift;
    ch.head.rotation.set(pose.headX, pose.headY - pose.torsoY, pose.headZ, 'YXZ');
    ch.torso.rotation.set(pose.torsoX, pose.torsoY, 0);

    // ---- eyes: blink, brows
    const period = 3.3 + ch.index * 0.9;
    const bt = (t + ph * 1.3) % period;
    const blink = bt < 0.13 ? 0.1 : 1;
    ch.eyes.forEach(e => (e.scale.y = blink * (1 - 0.55 * pose.squint)));
    const ed = clamp(lookY * 2.2, -1, 1) * (1 - pose.away), down = pose.eyesDown;
    ch.pupils.forEach(p => { p.position.x = ed * 0.022; p.position.y = -down * 0.024; p.position.z = 0.042 - Math.abs(ed) * 0.006 - down * 0.008; });
    const ts = clamp(pose.thumb * 1.6, 0, 1);
    ch.thumb.visible = ts > 0.01;
    ch.thumb.scale.setScalar(Math.max(ts, 0.001));
    if (ch.thumb.visible) {  // keep the thumb pointing straight up, whatever the arm is doing
      const up = new THREE.Vector3(0, 1, 0).applyQuaternion(ch.thumb.parent.getWorldQuaternion(new THREE.Quaternion()).invert());
      ch.thumb.position.set(0, -0.3, 0).addScaledVector(up, 0.09);
      ch.thumb.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), up);
    }
    ch.brows.forEach((b, i) => {
      b.position.y = 0.395 + pose.browUp * 0.03 + (voice ? open * 0.012 : 0);
      if (ch.c.hat === 'cap') b.position.y = Math.min(b.position.y, CAP_BROW_TOP);
      b.position.z = foreheadZ(b.position.x, b.position.y) + 0.012;
      const { x, y } = b.position;  // turned to follow the forehead's curve toward the temple
      b.rotation.y = -Math.atan2(foreheadZ(x + 0.01, y) - foreheadZ(x - 0.01, y), 0.02);
      b.rotation.z = (i ? -1 : 1) * pose.browUp * 0.15;
    });
  }

  // ---- camera
  let s = shots[0];
  for (const sh of shots) if (sh.start <= t) s = sh;
  aimCamera(s, t);
  renderer.render(scene, camera);
  drawBalloons(s, t);
}

function aimCamera(s, t) {
  const { pos, look, fov } = shotCamera(s, t);
  camera.position.copy(pos);
  camera.fov = fov; camera.updateProjectionMatrix();
  camera.lookAt(look);
  camera.updateMatrixWorld();
}

// ------------------------------------------------------------------ text balloons
// Balloons are drawn flat, on a see-through picture laid over the finished frame.
const overlay = document.createElement('canvas'), pen = overlay.getContext('2d');
const overlayCamera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1), overlayScene = new THREE.Scene();
const overlaySheet = new THREE.Mesh(new THREE.PlaneGeometry(2, 2),
  new THREE.MeshBasicMaterial({ transparent: true, premultipliedAlpha: true, depthTest: false, toneMapped: false }));
overlayScene.add(overlaySheet);
const BALLOON_FONT = '"Comic Sans MS", "Comic Neue", "Chalkboard SE", sans-serif';

function sizeOverlay() {  // for each movie, since each has its own picture size
  overlay.width = W; overlay.height = H;
  const m = overlaySheet.material;
  if (m.map) m.map.dispose();
  m.map = new THREE.CanvasTexture(overlay);
  m.map.colorSpace = THREE.SRGBColorSpace;
  m.map.generateMipmaps = false;
  m.map.minFilter = THREE.LinearFilter;
  m.needsUpdate = true;
}

// Where a character's head is in the picture, in pixels: center and radius. For someone behind the
// camera, that's a point well outside the picture on the correct side.
function headOnScreen(ch) {
  const p = headPos(ch).applyMatrix4(camera.matrixWorldInverse);
  if (p.z > -0.3) return { x: p.x < 0 ? -W : 2 * W, y: H * 0.45, r: 0 };
  const f = H / 2 / Math.tan(camera.fov * Math.PI / 360) / -p.z;  // pixels per meter at that distance
  return { x: W / 2 + p.x * f, y: H / 2 - p.y * f, r: 0.33 * f };
}

// Break the words into lines, in a font small enough for the balloon to fit the picture.
function layoutBalloon(text) {
  for (let size = H * 0.05; ; size *= 0.9) {
    pen.font = `${size}px ${BALLOON_FONT}`;
    const widest = Math.min(W * 0.42, size * 13), rows = [''];
    for (const word of text.split(/\s+/)) {
      const longer = rows[rows.length - 1] ? rows[rows.length - 1] + ' ' + word : word;
      if (pen.measureText(longer).width <= widest || !rows[rows.length - 1]) rows[rows.length - 1] = longer;
      else rows.push(word);
    }
    const w = Math.max(...rows.map(r => pen.measureText(r).width)) + size * 1.5, h = rows.length * size * 1.25 + size * 0.9;
    if ((h <= H * 0.4 && w <= W * 0.6) || size < H * 0.02) return { rows, size, w, h };
  }
}

// Choose a spot: above the owner's head if there's room, and never over a face if that can be helped.
function placeBalloon(box, owners, heads, taken) {
  const { w, h, size } = box, edge = H * 0.025;
  const overlap = (x, y, b) => Math.max(0, Math.min(x + w, b.x + b.w) - Math.max(x, b.x))
    * Math.max(0, Math.min(y + h, b.y + b.h) - Math.max(y, b.y)) / Math.min(w * h, b.w * b.h || 1);
  // each face with a margin around it, which leaves room for the balloon's tail
  const faces = heads.filter(p => p.r).map(({ x, y, r }) => {
    const m = r + size * 0.9;
    return { x: x - m, y: y - m, w: 2 * m, h: 2 * m };
  });
  const sides = owners.filter(p => !p.r).map(p => p.x < 0);  // owners outside the picture: keep off that edge
  const leftEdge = edge + (sides.includes(true) ? size * 1.5 : 0), rightEdge = edge + (sides.includes(false) ? size * 1.5 : 0);
  const cx = clamp(owners.reduce((a, p) => a + p.x, 0) / owners.length, 0, W);
  const top = Math.min(...owners.map(p => p.y - p.r));
  let best = null;
  for (let i = 0; i <= 24; i++) for (let j = 0; j <= 16; j++) {
    const x = lerp(leftEdge, W - rightEdge - w, i / 24), y = lerp(edge, H - edge - h, j / 16);
    const away = Math.hypot(x + w / 2 - cx, y + h - (top - H * 0.05)) / H;
    const cost = away + faces.reduce((a, f) => a + 4 * overlap(x, y, f), 0) + taken.reduce((a, b) => a + 12 * overlap(x, y, b), 0);
    if (!best || cost < best.cost) best = { x, y, w, h, cost };
  }
  return best;
}

function drawBalloons(s, t) {
  const showing = (movie.balloons || []).filter(b => b.start <= t && t < b.end);
  if (!showing.length) return;
  showing.sort((a, b) => a.who.length - b.who.length);  // one character's own balloon gets first choice of spot
  pen.clearRect(0, 0, W, H);
  // A balloon keeps its place for a whole shot, so it's placed as if at the moment it (or the shot) began.
  const all = Object.values(cast), taken = [], line = Math.max(1.5, H * 0.006);
  const boxes = showing.map(b => {
    aimCamera(s, Math.max(s.start, b.start));
    const layout = layoutBalloon(b.text);
    const spot = placeBalloon(layout, b.who.map(w => headOnScreen(cast[w])), all.map(headOnScreen), taken);
    taken.push(spot);
    return { ...layout, ...spot, who: b.who };
  });
  aimCamera(s, t);
  for (const b of boxes.reverse()) {  // shared balloons first, so their tails pass behind the others
    const shape = new Path2D(), r = Math.min(b.h / 2, b.size * 1.3);
    shape.roundRect(b.x, b.y, b.w, b.h, r);
    const shapes = [shape];
    for (const w of b.who) {  // a tail toward each owner's head, stopping just short of it
      const p = headOnScreen(cast[w]);
      if (p.x < 0 || p.x > W) { p.y = b.y + b.h / 2; p.r = 0; }  // out of the picture: point off that side
      const bx = clamp(p.x, b.x + r + b.size * 0.4, b.x + b.w - r - b.size * 0.4), by = clamp(p.y, b.y + b.h * 0.35, b.y + b.h * 0.65);
      const dx = p.x - bx, dy = p.y - by, d = Math.hypot(dx, dy) || 1, reach = d - p.r * 1.05;
      const tip = { x: clamp(bx + dx / d * reach, line, W - line), y: clamp(by + dy / d * reach, line, H - line) };
      const half = b.size * 0.4, tail = new Path2D();
      tail.moveTo(bx - dy / d * half, by + dx / d * half);
      tail.lineTo(tip.x, tip.y);
      tail.lineTo(bx + dy / d * half, by - dx / d * half);
      tail.closePath();
      if (reach > 0) shapes.push(tail);
    }
    // all the outlines first, then all the insides, so the pieces join into one shape
    pen.lineJoin = 'round'; pen.lineWidth = line * 2; pen.strokeStyle = '#15151a'; pen.fillStyle = '#ffffff';
    shapes.forEach(p => pen.stroke(p));
    shapes.forEach(p => pen.fill(p));
    pen.font = `${b.size}px ${BALLOON_FONT}`; pen.fillStyle = '#15151a'; pen.textAlign = 'center'; pen.textBaseline = 'middle';
    b.rows.forEach((row, i) => pen.fillText(row, b.x + b.w / 2, b.y + b.h / 2 + (i - (b.rows.length - 1) / 2) * b.size * 1.25));
  }
  overlaySheet.material.map.needsUpdate = true;
  renderer.autoClear = false;
  renderer.render(overlayScene, overlayCamera);
  renderer.autoClear = true;
}

// Send one frame, trying again if the connection fails (as it can on a very busy computer).
async function sendFrame(job, n, blob, tries = 4) {
  for (let k = 1; ; k++) {
    try {
      const r = await fetch(`/api/frame?job=${job}&n=${n}`, { method: 'POST', body: blob });
      if (r.ok) return;
      throw new Error('Frame upload failed');
    } catch (e) {
      if (k >= tries) throw e;
      await new Promise(res => setTimeout(res, 250 * k));
    }
  }
}

// Draw every frame and send it to the server; then ask it to encode the MP4.
export async function exportMovie(m, onProgress = () => {}) {
  const { frames, fps, job } = m;
  const inflight = new Set();
  for (let n = 0; n < frames; n++) {
    renderAt(n / fps);
    const blob = await new Promise(res => canvas.toBlob(res, 'image/jpeg', 0.92));
    const p = sendFrame(job, n, blob);
    inflight.add(p); p.finally(() => inflight.delete(p));
    if (inflight.size >= 6) await Promise.race(inflight);
    onProgress(n, frames);
  }
  await Promise.all(inflight);
  const r = await fetch(`/api/finish?job=${job}&frames=${frames}`, { method: 'POST' });
  const res = await r.json();
  if (!r.ok) throw new Error(res.error);
  return res;
}

export function showIdle() {
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.shadowMap.enabled = true;
  buildSet('room');
  camera.position.set(0, 1.75, 7); camera.lookAt(0, 1.05, 0);
  renderer.render(scene, camera);
}
export { prepare, renderAt };
