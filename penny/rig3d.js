/*
 * Penny & Friends — modello 3D originale e scheletro gerarchico.
 *
 * Nessuna libreria o modello di terzi: i personaggi sono costruiti con
 * solidi volumetrici e animati osso per osso. La pelle arriva dalle tavole
 * originali (pelo, orecchie, zampe e coda), non da texture generiche.
 * Il renderer WebGL mostra volume reale quando si voltano: non è una carta
 * che ruota e non scompare di profilo.
 *
 * API: PennyRig3D.buildModel(who), PennyRig3D.applyPose(model, stato),
 *      PennyRig3D.create(canvas, who) -> renderer oppure null.
 */
(function (global) {
  "use strict";

  const TAU = Math.PI * 2;
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const V3 = (x, y, z) => [x || 0, y || 0, z || 0];

  /* ---------------------------------------------------------- matrice 4x4
     Array in ordine column-major, direttamente utilizzabili da WebGL. */
  function mIdentity() {
    return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
  }
  function mMultiply(a, b) {
    const out = new Array(16);
    for (let c = 0; c < 4; c++) {
      for (let r = 0; r < 4; r++) {
        out[c * 4 + r] =
          a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] +
          a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3];
      }
    }
    return out;
  }
  function mTranslate(x, y, z) {
    return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1];
  }
  function mScale(x, y, z) {
    return [x, 0, 0, 0, 0, y, 0, 0, 0, 0, z, 0, 0, 0, 0, 1];
  }
  function mRotX(a) {
    const c = Math.cos(a), s = Math.sin(a);
    return [1, 0, 0, 0, 0, c, s, 0, 0, -s, c, 0, 0, 0, 0, 1];
  }
  function mRotY(a) {
    const c = Math.cos(a), s = Math.sin(a);
    return [c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1];
  }
  function mRotZ(a) {
    const c = Math.cos(a), s = Math.sin(a);
    return [c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
  }
  function mCompose(p, r, s) {
    let m = mMultiply(mTranslate(p[0], p[1], p[2]), mRotZ(r[2]));
    m = mMultiply(m, mRotY(r[1]));
    m = mMultiply(m, mRotX(r[0]));
    return mMultiply(m, mScale(s[0], s[1], s[2]));
  }
  function mPerspective(fovy, aspect, near, far) {
    const f = 1 / Math.tan(fovy / 2);
    const nf = 1 / (near - far);
    return [f / aspect, 0, 0, 0, 0, f, 0, 0,
      0, 0, (far + near) * nf, -1, 0, 0, 2 * far * near * nf, 0];
  }
  function mLookAt(eye, center, up) {
    let zx = eye[0] - center[0], zy = eye[1] - center[1], zz = eye[2] - center[2];
    let len = Math.hypot(zx, zy, zz) || 1;
    zx /= len; zy /= len; zz /= len;
    let xx = up[1] * zz - up[2] * zy;
    let xy = up[2] * zx - up[0] * zz;
    let xz = up[0] * zy - up[1] * zx;
    len = Math.hypot(xx, xy, xz) || 1;
    xx /= len; xy /= len; xz /= len;
    const yx = zy * xz - zz * xy;
    const yy = zz * xx - zx * xz;
    const yz = zx * xy - zy * xx;
    return [
      xx, yx, zx, 0,
      xy, yy, zy, 0,
      xz, yz, zz, 0,
      -(xx * eye[0] + xy * eye[1] + xz * eye[2]),
      -(yx * eye[0] + yy * eye[1] + yz * eye[2]),
      -(zx * eye[0] + zy * eye[1] + zz * eye[2]), 1
    ];
  }
  function normalMatrix(m) {
    // Cofattori della parte 3x3: corretta anche con scale non uniformi.
    const a00 = m[0], a01 = m[4], a02 = m[8];
    const a10 = m[1], a11 = m[5], a12 = m[9];
    const a20 = m[2], a21 = m[6], a22 = m[10];
    const det = a00 * (a11 * a22 - a12 * a21) -
                a01 * (a10 * a22 - a12 * a20) +
                a02 * (a10 * a21 - a11 * a20);
    if (Math.abs(det) < 1e-8) return [1, 0, 0, 0, 1, 0, 0, 0, 1];
    const id = 1 / det;
    return [
      (a11 * a22 - a12 * a21) * id,
      (a02 * a21 - a01 * a22) * id,
      (a01 * a12 - a02 * a11) * id,
      (a12 * a20 - a10 * a22) * id,
      (a00 * a22 - a02 * a20) * id,
      (a02 * a10 - a00 * a12) * id,
      (a10 * a21 - a11 * a20) * id,
      (a01 * a20 - a00 * a21) * id,
      (a00 * a11 - a01 * a10) * id
    ];
  }

  /* ------------------------------------------------------------- scheletro */
  function makeBone(name, parent, p, r, mesh, bones) {
    const b = {
      name,
      parent: parent || null,
      p: V3(p && p[0], p && p[1], p && p[2]),
      r: V3(r && r[0], r && r[1], r && r[2]),
      bs: [1, 1, 1],
      mesh: mesh || null,
      children: [],
      bindP: V3(p && p[0], p && p[1], p && p[2]),
      bindR: V3(r && r[0], r && r[1], r && r[2]),
      ms: mesh ? mesh.scale.slice() : [1, 1, 1],
      moff: mesh && mesh.offset ? mesh.offset.slice() : [0, 0, 0],
      visible: true
    };
    if (parent) parent.children.push(b);
    if (bones) bones[name] = b;
    return b;
  }
  function M(shape, scale, color, offset, texture) {
    return { shape, scale, color, offset: offset || [0, 0, 0],
             texture: texture || null };
  }
  // Le texture non sono immagini di terzi: sono ritagli delle tavole
  // originali già disegnate per Nina, Buddy e Penny. Ogni osso conserva
  // anche il colore anatomico di base, così il pelo bianco/crema resta tale.
  function RT(who, part, rect, fur) {
    return { source: `rig_${who}_${part}`,
             rect: rect || [0.16, 0.12, 0.84, 0.88],
             fur: fur === undefined ? 1 : fur, tint: 1 };
  }
  function PT(rect, fur) {
    return { source: "penny_idle", rect: rect || [0.20, 0.10, 0.80, 0.90],
             fur: fur || 0, tint: 0 };
  }
  const FUR_BODY = [0.18, 0.16, 0.82, 0.84];
  const FUR_HEAD = [0.56, 0.26, 0.94, 0.76];
  const FUR_MUZZLE = [0.50, 0.52, 0.90, 0.88];
  const FUR_EAR = [0.24, 0.16, 0.76, 0.80];
  const FUR_LEG_U = [0.22, 0.10, 0.78, 0.66];
  const FUR_LEG_L = [0.20, 0.34, 0.80, 0.88];
  const FUR_PAW = [0.18, 0.66, 0.82, 0.96];
  const FUR_TAIL = [0.14, 0.18, 0.86, 0.82];

  function buildQuadruped(who) {
    const bones = {};
    const cat = who === "nina";
    const body = cat ? [0.20, 0.21, 0.25] : [0.72, 0.48, 0.23];
    const dark = cat ? [0.11, 0.12, 0.15] : [0.42, 0.25, 0.10];
    const light = cat ? [0.56, 0.57, 0.60] : [0.94, 0.79, 0.52];
    const nose = [0.07, 0.06, 0.07];
    const iris = cat ? [0.38, 0.72, 0.38] : [0.32, 0.18, 0.08];
    const root = makeBone("root", null, [0, 0, 0], [0, 0, 0], null, bones);
    const hips = makeBone("hips", root, [0, 1.34, 0], [0, 0, 0],
      M("sphere", cat ? [0.74, 0.54, 0.43] : [0.82, 0.58, 0.47], body,
        null, RT(who, "body", FUR_BODY, 1)), bones);
    const spine = makeBone("spine", hips, [0.24, 0.13, 0], [0, 0, 0], null, bones);
    const chest = makeBone("chest", spine, [0.43, 0.10, 0], [0, 0, 0],
      M("sphere", cat ? [0.58, 0.60, 0.43] : [0.64, 0.64, 0.48], body,
        null, RT(who, "body", [0.20, 0.10, 0.84, 0.78], 1)), bones);
    const neck = makeBone("neck", chest, [0.43, 0.34, 0], [0, 0, 0], null, bones);
    // Il punto di presa è un osso vero: la collottola resta l'ancora anche
    // quando il corpo e la testa cambiano posa.
    const scruff = makeBone("scruff", neck, [0.16, 0.40, 0], [0, 0, 0], null, bones);
    const head = makeBone("head", scruff, [0.08, -0.10, 0], [0, 0, 0],
      M("sphere", cat ? [0.53, 0.49, 0.46] : [0.57, 0.53, 0.49], body,
        null, RT(who, "head", FUR_HEAD, 1)), bones);
    makeBone("muzzle", head, [0.42, -0.11, 0], [0, 0, 0],
      M("sphere", cat ? [0.29, 0.19, 0.25] : [0.35, 0.22, 0.29], light,
        null, RT(who, "head", FUR_MUZZLE, 1)), bones);
    makeBone("nose", head, [0.65, -0.055, 0], [0, 0, 0],
      M("sphere", [0.105, 0.085, 0.115], nose), bones);
    makeBone("mouth", head, [0.62, -0.21, 0], [0, 0, 0],
      M("sphere", [0.09, 0.032, 0.10], dark), bones);

    // Orecchie e occhi sono ossa: seguono testa, umore e sguardo.
    for (const side of [-1, 1]) {
      const tag = side < 0 ? "l" : "r";
      const earScale = cat ? [0.20, 0.34, 0.16] : [0.18, 0.38, 0.17];
      makeBone("ear_" + tag, head,
        cat ? [-0.02, 0.45, side * 0.29] : [0.02, 0.35, side * 0.40],
        [0, 0, side * (cat ? 0.12 : 0.48)],
        M(cat ? "cone" : "sphere", earScale, dark, null,
          RT(who, "ear", FUR_EAR, 1)), bones);
      const eye = makeBone("eye_" + tag, head, [0.40, 0.11, side * 0.225],
        [0, 0, 0], M("sphere", [0.105, 0.125, 0.075], [0.95, 0.94, 0.86]), bones);
      makeBone("pupil_" + tag, eye, [0.064, 0, 0], [0, 0, 0],
        M("sphere", [0.047, 0.062, 0.034], iris), bones);
      makeBone("glint_" + tag, eye, [0.093, 0.038, side * 0.016], [0, 0, 0],
        M("sphere", [0.018, 0.018, 0.018], [1, 1, 1]), bones);
    }

    // Quattro zampe, due ossa ciascuna, con piede autonomo.
    const legs = [
      ["front_l", chest, 0.37, 0.31, -1],
      ["front_r", chest, 0.37, 0.31, 1],
      ["hind_l", hips, -0.43, 0.30, -1],
      ["hind_r", hips, -0.43, 0.30, 1]
    ];
    for (const [name, parent, x, z, side] of legs) {
      const front = name.startsWith("front");
      const upperPart = front ? "leg_fu" : "leg_hu";
      const lowerPart = front ? "leg_fl" : "leg_hl";
      const upper = makeBone(name, parent, [x, -0.32, z * side], [0, 0, 0],
        M("sphere", front ? [0.15, 0.34, 0.15] : [0.20, 0.35, 0.19], body,
          [0, -0.27, 0], RT(who, upperPart, FUR_LEG_U, 1)), bones);
      const lower = makeBone(name.replace("front", "fore").replace("hind", "shin"),
        upper, [0, -0.50, 0], [0, 0, 0],
        M("sphere", [0.115, 0.28, 0.115], dark, [0, -0.22, 0],
          RT(who, lowerPart, FUR_LEG_L, 1)), bones);
      makeBone(name + "_paw", lower, [0, -0.44, 0], [0, 0, 0],
        M("sphere", [0.18, 0.11, 0.21], light, [0.05, -0.025, 0],
          RT(who, lowerPart, FUR_PAW, 1)), bones);
    }

    // Coda a catena: ogni segmento eredita il movimento del precedente.
    const tailCount = cat ? 4 : 3;
    let tailParent = hips;
    let tailX = -0.64;
    for (let i = 0; i < tailCount; i++) {
      const len = cat ? 0.43 - i * 0.035 : 0.36 - i * 0.035;
      const radius = (cat ? 0.105 : 0.14) - i * 0.012;
      const node = makeBone("tail_" + i, tailParent,
        i === 0 ? [tailX, 0.20, 0] : [-len * 1.18, 0, 0],
        [0, 0, cat ? -0.62 : -0.85],
        M("sphere", [len * 0.62, radius, radius], i === tailCount - 1 ? light : body,
          [-len * 0.48, 0, 0],
          RT(who, i < tailCount - 1 ? "tail_base" : "tail_tip", FUR_TAIL, 1)), bones);
      tailParent = node;
      tailX = -len;
    }
    return { who, root, bones, kind: "quadruped" };
  }

  function buildPenny() {
    const bones = {};
    const blue = [0.27, 0.42, 0.76];
    const pale = [0.82, 0.90, 0.98];
    const coral = [0.93, 0.42, 0.31];
    const gold = [0.96, 0.70, 0.20];
    const ink = [0.07, 0.08, 0.12];
    const root = makeBone("root", null, [0, 0, 0], [0, 0, 0], null, bones);
    // La punta appoggia davvero sul pavimento: niente pennina sospesa.
    const body = makeBone("body", root, [0, 1.11, 0], [0, 0, 0],
      M("cylinder", [0.40, 0.86, 0.40], blue, null,
        PT([0.26, 0.22, 0.74, 0.76], 0)), bones);
    makeBone("band", body, [0, 0.50, 0], [0, 0, 0],
      M("cylinder", [0.415, 0.10, 0.415], coral, null,
        PT([0.25, 0.12, 0.75, 0.28], 0)), bones);
    makeBone("cap", body, [0, 0.93, 0], [0, 0, 0],
      M("sphere", [0.43, 0.17, 0.43], pale, null,
        PT([0.24, 0.04, 0.76, 0.22], 0)), bones);
    makeBone("tip", body, [0, -0.99, 0], [0, 0, Math.PI],
      M("cone", [0.39, 0.64, 0.39], pale, [0, -0.20, 0],
        PT([0.24, 0.80, 0.76, 0.98], 0)), bones);
    makeBone("star", body, [0, 1.16, 0], [0, 0, 0],
      M("sphere", [0.17, 0.17, 0.10], gold), bones);
    makeBone("head", body, [0.02, 0.22, 0], [0, 0, 0], null, bones);
    for (const side of [-1, 1]) {
      const tag = side < 0 ? "l" : "r";
      const eye = makeBone("eye_" + tag, "head" in bones ? bones.head : body,
        [0.36, 0.20, side * 0.14], [0, 0, 0],
        M("sphere", [0.072, 0.092, 0.065], [1, 1, 1]), bones);
      makeBone("pupil_" + tag, eye, [0.052, 0, 0], [0, 0, 0],
        M("sphere", [0.033, 0.044, 0.026], ink), bones);
      makeBone("glint_" + tag, eye, [0.074, 0.030, side * 0.012], [0, 0, 0],
        M("sphere", [0.013, 0.013, 0.013], [1, 1, 1]), bones);
      const arm = makeBone("arm_" + tag, body, [0.02, 0.18, side * 0.40],
        [side * 0.25, 0, side * 0.25],
        M("sphere", [0.09, 0.30, 0.09], blue, [0, -0.24, 0],
          PT([0.20, 0.30, 0.80, 0.66], 0)), bones);
      makeBone("hand_" + tag, arm, [0, -0.47, 0], [0, 0, 0],
        M("sphere", [0.11, 0.11, 0.11], pale, null,
          PT([0.18, 0.05, 0.82, 0.25], 0)), bones);
    }
    makeBone("mouth", bones.head, [0.39, 0.01, 0], [0, 0, 0],
      M("sphere", [0.055, 0.030, 0.085], ink), bones);
    return { who: "penny", root, bones, kind: "pen" };
  }

  function buildModel(who) {
    if (who === "penny") return buildPenny();
    return buildQuadruped(who === "buddy" ? "buddy" : "nina");
  }

  function eachBone(model, fn) {
    (function walk(b) {
      fn(b);
      b.children.forEach(walk);
    })(model.root);
  }
  function resetPose(model) {
    eachBone(model, b => {
      b.p = b.bindP.slice();
      b.r = b.bindR.slice();
      b.bs = [1, 1, 1];
      if (b.mesh) {
        b.ms = b.mesh.scale.slice();
        b.moff = b.mesh.offset.slice();
      }
      b.visible = true;
    });
  }
  function B(model, name) { return model.bones[name]; }
  function rot(model, name, x, y, z) {
    const b = B(model, name);
    if (!b) return;
    if (x !== undefined) b.r[0] = x;
    if (y !== undefined) b.r[1] = y;
    if (z !== undefined) b.r[2] = z;
  }
  function addRot(model, name, x, y, z) {
    const b = B(model, name);
    if (!b) return;
    b.r[0] += x || 0; b.r[1] += y || 0; b.r[2] += z || 0;
  }
  function scaleBone(model, name, x, y, z) {
    const b = B(model, name);
    if (b) b.ms = [x, y, z];
  }
  function blinkAmount(t, offset) {
    const q = (t + offset) % 4.7;
    if (q < 4.38 || q > 4.60) return 1;
    return Math.max(0.08, Math.abs((q - 4.49) / 0.11));
  }
  function doBlink(model, t, offset) {
    const v = blinkAmount(t, offset || 0);
    for (const side of ["l", "r"]) {
      const eye = B(model, "eye_" + side);
      if (eye) {
        const base = eye.mesh.scale;
        eye.ms = [base[0], base[1] * v, base[2]];
        const pupil = B(model, "pupil_" + side);
        if (pupil) {
          const pb = pupil.mesh.scale;
          pupil.ms = [pb[0], pb[1] * v, pb[2]];
        }
      }
    }
  }


  /* Pelli complete disegnate negli originali. Il modello resta volumetrico:
     ogni osso ritaglia la propria parte dalla stessa tavola, così occhi,
     espressione, pelo e colori non spariscono quando cambia la posa. */
  const POSE_SKINS = {
    nina: { base: "nina_idle", dangle: "nina_dangle", angry: "nina_rear" },
    buddy: { base: "buddy_idle", dangle: "buddy_dangle", angry: "buddy_sad" },
    penny: { base: "penny_idle", dangle: "penny_dangle", angry: "penny_sad" }
  };
  const SKIN_REFERENCE_STATE = {
    base: { time: 0, yaw: -0.25, action: "idle" },
    dangle: { time: 1050, yaw: -0.25, lifting: true,
              lift_pose: "dangle", lift_progress: 1 },
    angry: { time: 1200, yaw: -0.25, action: "think", angry: true }
  };
  const SKIN_DETAIL_BONES = new Set([
    "eye_l", "eye_r", "pupil_l", "pupil_r", "glint_l", "glint_r",
    "nose", "mouth"
  ]);

  function worldMatricesFor(model) {
    const worlds = {};
    (function walk(b, parent) {
      const world = mMultiply(parent, mCompose(b.p, b.r, b.bs));
      worlds[b.name] = world;
      b.children.forEach(c => walk(c, world));
    })(model.root, mIdentity());
    return worlds;
  }

  function skinNameForState(state) {
    const s = state || {};
    if (s.angry) return "angry";
    if (s.lifting || s.falling) return "dangle";
    return "base";
  }

  function referenceSkin(renderer, name) {
    const who = renderer.who;
    const sources = POSE_SKINS[who] || POSE_SKINS.buddy;
    const source = sources[name] || sources.base;
    const refState = SKIN_REFERENCE_STATE[name] || SKIN_REFERENCE_STATE.base;
    const model = buildModel(who);
    applyPose(model, Object.assign({}, refState, { who }));
    const worlds = worldMatricesFor(model);
    const eye = who === "penny" ? [3.3, 2.6, 6.4] : [3.4, 2.5, 6.3];
    const w = 360, h = 400;
    const vp = mMultiply(
      mPerspective(32 * Math.PI / 180, w / h, 0.1, 30),
      mLookAt(eye, [0, 1.20, 0], [0, 1, 0]));
    const bounds = {};
    let minx = Infinity, maxx = -Infinity, miny = Infinity, maxy = -Infinity;
    for (const b of Object.values(model.bones)) {
      if (!b.mesh) continue;
      let mm = mMultiply(worlds[b.name],
        mTranslate(b.moff[0], b.moff[1], b.moff[2]));
      mm = mMultiply(mm, mScale(b.ms[0], b.ms[1], b.ms[2]));
      let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
      for (const p of renderer._unitPoints(b.mesh.shape)) {
        const clip = renderer._clip(vp, renderer._clip(mm, p));
        if (clip[3] <= 0.02) continue;
        const x = clip[0] / clip[3], y = clip[1] / clip[3];
        x0 = Math.min(x0, x); x1 = Math.max(x1, x);
        y0 = Math.min(y0, y); y1 = Math.max(y1, y);
      }
      if (!isFinite(x0)) continue;
      bounds[b.name] = { x0, x1, y0, y1 };
      minx = Math.min(minx, x0); maxx = Math.max(maxx, x1);
      miny = Math.min(miny, y0); maxy = Math.max(maxy, y1);
    }
    const width = Math.max(0.0001, maxx - minx);
    const height = Math.max(0.0001, maxy - miny);
    const rects = {};
    for (const [bone, b] of Object.entries(bounds)) {
      const rw = (b.x1 - b.x0) / width;
      const rh = (b.y1 - b.y0) / height;
      const px = Math.max(0.002, rw * 0.025);
      const py = Math.max(0.002, rh * 0.025);
      rects[bone] = [
        clamp((b.x0 - minx) / width - px, 0, 1),
        clamp((maxy - b.y1) / height - py, 0, 1),
        clamp((b.x1 - minx) / width + px, 0, 1),
        clamp((maxy - b.y0) / height + py, 0, 1)
      ];
    }
    return { source, rects,
             fur: who === "penny" ? 0 : 1,
             tint: 0, skin: true };
  }

  function skinFor(renderer, name) {
    if (!renderer._skinCache) renderer._skinCache = {};
    if (!renderer._skinCache[name]) {
      renderer._skinCache[name] = referenceSkin(renderer, name);
    }
    return renderer._skinCache[name];
  }

  function applySkin(renderer, state) {
    const name = skinNameForState(state);
    const skin = skinFor(renderer, name);
    const entry = renderer._texture({ source: skin.source });
    const active = !!(entry && entry.ready);
    for (const b of Object.values(renderer.model.bones)) {
      if (!b.mesh) continue;
      b.mesh.skin = active && skin.rects[b.name] ? {
        source: skin.source, rect: skin.rects[b.name],
        fur: skin.fur, tint: 0, skin: true
      } : null;
      if (active && SKIN_DETAIL_BONES.has(b.name)) b.visible = false;
    }
    return active;
  }

  /* -------------------------------------------------- animazioni personali
     Ogni personaggio ha tempi, appoggi, coda e gesti propri. Lo stato
     ricevuto dalla pagina contiene soltanto ciò che serve al movimento. */
  function applyPose(model, state) {
    resetPose(model);
    const s = state || {};
    const t = (s.time || 0) / 1000;
    const who = model.who;
    const reduced = !!s.reduced;
    const moving = !!s.moving;
    const speed = Math.abs(s.speed || 0);
    const lift = !!(s.lifting || s.falling);
    const action = s.action || "idle";
    const baseYaw = s.yaw === undefined ? -0.25 : s.yaw;
    const gaze = clamp(s.gaze || 0, -1, 1);
    const root = model.root;
    root.r[1] = baseYaw;

    if (model.kind === "pen") {
      const tt = reduced ? 0 : t;
      const bob = moving ? Math.abs(Math.sin(tt * 7.5)) * 0.13
                         : Math.sin(tt * 2.1) * 0.045;
      root.p[1] = bob;
      rot(model, "body", 0, 0, Math.sin(tt * 1.7) * 0.035);
      rot(model, "head", 0, gaze * 0.18, gaze * 0.05);
      rot(model, "arm_l", Math.sin(tt * 2.2) * 0.10, 0, -0.18);
      rot(model, "arm_r", -Math.sin(tt * 2.2) * 0.10, 0, 0.18);
      rot(model, "star", 0, tt * 0.7, 0);
      if (moving) {
        addRot(model, "body", 0, 0, Math.sin(tt * 7.5) * 0.09);
        addRot(model, "arm_l", 0, 0, -0.35);
        addRot(model, "arm_r", 0, 0, 0.35);
      }
      if (lift) {
        const pose = s.lift_pose || (s.falling ? "fall" : "dangle");
        const isFall = ["fall", "fall_left", "fall_right"].includes(pose);
        const held = ["held", "held_left", "held_right"].includes(pose);
        const isGrab = pose === "grab";
        const isLift = ["lift", "lift_left", "lift_right"].includes(pose);
        const isRise = ["rise", "rise_left", "rise_right"].includes(pose);
        const side = /_left$/.test(pose) ? -1 : (/_right$/.test(pose) ? 1 : 0);
        root.r[1] += Math.sin(tt * 1.55) * (held ? 0.10 : 0.22);
        root.p[1] += (isGrab || isLift || isRise) ? 0.16 : 0.06;
        const bodyAngle = isFall ? -0.28 :
          (isGrab ? -0.64 : (isLift ? -0.38 : (isRise ? -0.20 : -0.10)));
        rot(model, "body", 0, 0, bodyAngle - side * 0.10);
        rot(model, "head", 0, gaze * 0.15,
          held ? 0.30 : (isFall ? -0.08 : (isGrab ? 0.38 : 0.16)));
        if (isFall) {
          rot(model, "arm_l", -1.0, 0, -1.15);
          rot(model, "arm_r", -1.0, 0, 1.15);
          addRot(model, "star", 0.5, 0, 0.4);
        } else if (held) {
          root.p[1] += Math.abs(Math.sin(tt * 5.5)) * 0.045;
          rot(model, "arm_l", -0.55, 0, -0.58 - side * 0.16);
          rot(model, "arm_r", -0.55, 0, 0.58 - side * 0.16);
        } else {
          const reach = isGrab ? -1.12 : (isLift ? -0.95 :
            (isRise ? -0.86 : -0.68));
          const open = isGrab ? 0.92 : ((isLift || isRise) ? 0.72 : 0.85);
          rot(model, "arm_l", reach, 0, -open - side * 0.20);
          rot(model, "arm_r", reach, 0, open - side * 0.20);
        }
      } else if (action === "sleep" || s.sleeping) {
        root.p[1] = -0.26;
        rot(model, "body", 0, 0, 0.34);
        rot(model, "head", 0, 0, -0.30);
        rot(model, "arm_l", 0.5, 0, -0.10);
        rot(model, "arm_r", 0.5, 0, 0.10);
        doBlink(model, 0, 4.49);
      } else if (action === "dance") {
        root.r[1] = baseYaw + tt * 2.25;
        root.p[1] = Math.abs(Math.sin(tt * 4.2)) * 0.18;
        rot(model, "arm_l", -1.2, 0, -0.95);
        rot(model, "arm_r", -1.2, 0, 0.95);
        rot(model, "body", 0, 0, Math.sin(tt * 4.2) * 0.14);
      } else if (action === "jump" || action === "rear") {
        root.p[1] = 0.20 + Math.abs(Math.sin(tt * 4.0)) * 0.10;
        rot(model, "arm_l", -1.0, 0, -0.75);
        rot(model, "arm_r", -1.0, 0, 0.75);
        rot(model, "body", 0, 0, -0.12);
      } else if (action === "groom" || action === "think") {
        rot(model, "head", 0.10, gaze * 0.25, action === "groom" ? -0.42 : 0.18);
        addRot(model, "arm_l", 0, 0, -0.65);
      } else if (s.happy || s.reacting) {
        root.p[1] += Math.abs(Math.sin(tt * 6.0)) * 0.10;
        rot(model, "arm_l", -0.6, 0, -0.70);
        rot(model, "arm_r", -0.6, 0, 0.70);
      }
      if (s.angry) {
        addRot(model, "body", 0, 0, Math.sin(tt * 18) * 0.10);
        rot(model, "arm_l", -0.5, 0, -1.0);
        rot(model, "arm_r", -0.5, 0, 1.0);
      }
      if (!reduced && !(action === "sleep" || s.sleeping)) doBlink(model, t, 0.7);
      root.r[2] += (s.lean || 0) * 0.35;
      model.lastPose = { rootY: root.p[1], yaw: root.r[1], action, lift };
      return model;
    }

    // Nina: appoggio felpato, coda lunga che bilancia, orecchie attente.
    // Buddy: baricentro più basso, molleggio allegro, orecchie e coda libere.
    const cat = who === "nina";
    const tt = reduced ? 0 : t;
    const gaitRate = cat ? 8.2 : 9.4;
    const phase = tt * gaitRate;
    const gait = moving ? clamp(speed / 85, 0.25, 1) : 0;
    const bob = moving
      ? Math.abs(Math.sin(phase)) * (cat ? 0.035 : 0.065)
      : Math.sin(tt * (cat ? 1.7 : 2.0)) * 0.018;
    root.p[1] = bob;
    rot(model, "spine", 0, 0, moving ? Math.sin(phase) * 0.025 : 0);
    rot(model, "chest", 0, 0, moving ? Math.sin(phase + 0.7) * 0.035 : 0);
    rot(model, "head", 0, gaze * 0.20, gaze * 0.045 +
      (cat ? Math.sin(tt * 0.83) * 0.025 : Math.sin(tt * 1.1) * 0.018));
    rot(model, "ear_l", 0, 0, cat ? 0.10 : 0.46);
    rot(model, "ear_r", 0, 0, cat ? -0.10 : -0.46);

    const legNames = ["front_l", "front_r", "hind_l", "hind_r"];
    const offsets = [0, Math.PI, Math.PI * 0.5, Math.PI * 1.5];
    legNames.forEach((name, i) => {
      const lowerName = name.replace("front", "fore").replace("hind", "shin");
      const wave = Math.sin(phase + offsets[i]);
      const swing = wave * (cat ? 0.43 : 0.52) * gait;
      rot(model, name, 0, 0, swing);
      rot(model, lowerName, 0, 0, -Math.max(0, -wave) * 0.62 * gait);
      rot(model, name + "_paw", 0, 0, -swing * 0.45);
    });

    // Coda: Nina disegna esse lente; Buddy scodinzola sul piano orizzontale.
    for (let i = 0; i < 4; i++) {
      if (!B(model, "tail_" + i)) continue;
      const sway = Math.sin(tt * (cat ? 1.55 : 4.2) + i * 0.62);
      rot(model, "tail_" + i, 0,
        cat ? sway * 0.10 : sway * (s.happy || s.reacting ? 0.42 : 0.23),
        (cat ? -0.62 : -0.85) + sway * (cat ? 0.12 : 0.08) - i * 0.04);
    }
    if (!cat) {
      addRot(model, "ear_l", Math.sin(phase) * 0.11 * gait, 0, 0);
      addRot(model, "ear_r", -Math.sin(phase) * 0.11 * gait, 0, 0);
    }

    if (lift) {
      // Presa per la collottola: il dorso diventa verticale, con la testa in
      // alto e le zampe che pendono. In braccio il corpo resta raccolto;
      // la caduta ha invece il riflesso di raddrizzamento.
      const pose = s.lift_pose || (s.falling ? "fall" : "dangle");
      const isFall = ["fall", "fall_left", "fall_right"].includes(pose);
      const held = ["held", "held_left", "held_right"].includes(pose);
      const isGrab = pose === "grab";
      const isLift = ["lift", "lift_left", "lift_right"].includes(pose);
      const isRise = ["rise", "rise_left", "rise_right"].includes(pose);
      const side = /_left$/.test(pose) ? -1 : (/_right$/.test(pose) ? 1 : 0);
      const progress = clamp(s.lift_progress === undefined ? 1 : s.lift_progress, 0, 1);
      const sway = Math.sin(tt * (held ? 4.2 : 1.7));
      let bodyAngle;
      if (isFall) bodyAngle = -0.10 + side * 0.10;
      else if (held) bodyAngle = 0.58 + side * 0.13;
      else if (isGrab) bodyAngle = 0.08 + 0.22 * progress;
      else if (isLift) bodyAngle = 0.28 + 0.45 * progress;
      else if (isRise) bodyAngle = 0.78 + 0.48 * progress;
      else bodyAngle = 1.50 + side * 0.14;
      root.r[1] += sway * (held ? 0.035 : 0.075) + side * 0.16;
      root.r[2] = bodyAngle;
      root.p[1] += (isGrab || isLift || isRise) ? 0.16 : 0.08;
      rot(model, "spine", 0, 0,
        held ? -0.08 : ((isGrab || isLift || isRise) ? -0.15 : -0.05));
      const scruffHang = !isFall && !held && !isGrab && !isLift && !isRise;
      if (scruffHang) {
        // Il peso passa dalla collottola: collo e testa cedono in avanti,
        // il dorso resta quasi verticale e il muso non punta più in alto.
        // La testa scende sotto il punto di presa e le orecchie si
        // afflosciano ai lati: la mano resta davvero sopra la collottola.
        rot(model, "neck", 0, 0, -1.35);
        rot(model, "head", 0, gaze * 0.16, -0.10);
        B(model, "head").p[1] = -0.55;
        for (const name of ["ear_l", "ear_r"]) {
          const ear = B(model, name);
          ear.p[1] = 0.15;
        }
        rot(model, "ear_l", 0, 0, 2.20);
        rot(model, "ear_r", 0, 0, -2.20);
      } else {
        rot(model, "neck", 0, 0, 0);
        rot(model, "head", 0, gaze * 0.22,
          held ? 0.18 : (isFall ? -0.10 : (isGrab ? 0.28 : 0.12)));
      }
      if (isGrab) {
        // Presa appena accennata: corpo quasi orizzontale, zampe che
        // cercano ancora il pavimento.
        rot(model, "front_l", 0, 0, -0.42);
        rot(model, "front_r", 0, 0, -0.30);
        rot(model, "fore_l", 0, 0, -0.36);
        rot(model, "fore_r", 0, 0, -0.28);
        rot(model, "hind_l", 0, 0, -0.20);
        rot(model, "hind_r", 0, 0, -0.32);
        rot(model, "shin_l", 0, 0, -0.18);
        rot(model, "shin_r", 0, 0, -0.24);
      } else if (isLift || isRise) {
        // Appena staccato da terra: le zampe lasciano il pavimento, poi si
        // raccolgono mentre il corpo si raddrizza.
        const reach = isLift ? 0.55 + 0.45 * progress
                             : 0.82 + 0.35 * progress;
        rot(model, "front_l", 0, 0, -0.25 - reach * 0.75);
        rot(model, "front_r", 0, 0, -0.15 - reach * 0.75);
        rot(model, "fore_l", 0, 0, -0.55 - reach * 0.35);
        rot(model, "fore_r", 0, 0, -0.45 - reach * 0.35);
        rot(model, "hind_l", 0, 0, -0.40 - reach * 0.35);
        rot(model, "hind_r", 0, 0, -0.52 - reach * 0.35);
        rot(model, "shin_l", 0, 0, -0.35 - reach * 0.30);
        rot(model, "shin_r", 0, 0, -0.42 - reach * 0.30);
      } else if (isFall) {
        // In caduta: arti aperti e orecchie indietro, lettura immediata.
        rot(model, "front_l", 0, 0, 0.30 + side * 0.12);
        rot(model, "front_r", 0, 0, 0.22 + side * 0.12);
        rot(model, "fore_l", 0, 0, 0.18);
        rot(model, "fore_r", 0, 0, 0.12);
        rot(model, "hind_l", 0, 0, -0.28 + side * 0.10);
        rot(model, "hind_r", 0, 0, -0.36 + side * 0.10);
        rot(model, "shin_l", 0, 0, -0.30);
        rot(model, "shin_r", 0, 0, -0.24);
        addRot(model, "ear_l", 0, 0, 0.28);
        addRot(model, "ear_r", 0, 0, -0.28);
      } else if (held) {
        // In braccio: zampe raccolte e appoggi morbidi.
        rot(model, "front_l", 0, 0, -0.72 + sway * 0.05 - side * 0.10);
        rot(model, "front_r", 0, 0, -0.62 - sway * 0.05 - side * 0.10);
        rot(model, "fore_l", 0, 0, -0.78);
        rot(model, "fore_r", 0, 0, -0.70);
        rot(model, "hind_l", 0, 0, -0.92 + side * 0.08);
        rot(model, "hind_r", 0, 0, -1.02 + side * 0.08);
        rot(model, "shin_l", 0, 0, -0.50);
        rot(model, "shin_r", 0, 0, -0.42);
        root.p[1] += Math.abs(Math.sin(tt * 5.2)) * 0.035;
      } else {
        // Penzolamento dalla collottola: le zampe cadono lungo il corpo,
        // non restano divaricate come se il cane fosse sorretto per la pancia.
        rot(model, "front_l", 0, 0, -1.22 + sway * 0.07 - side * 0.10);
        rot(model, "front_r", 0, 0, -1.12 - sway * 0.07 - side * 0.10);
        rot(model, "fore_l", 0, 0, -0.20);
        rot(model, "fore_r", 0, 0, -0.30);
        rot(model, "hind_l", 0, 0, -1.36 + sway * 0.06 + side * 0.08);
        rot(model, "hind_r", 0, 0, -1.46 - sway * 0.06 + side * 0.08);
        rot(model, "shin_l", 0, 0, 0.22);
        rot(model, "shin_r", 0, 0, 0.16);
      }
      for (let i = 0; i < 4; i++) {
        if (B(model, "tail_" + i))
          addRot(model, "tail_" + i, 0,
            Math.sin(tt * (held ? 4.4 : 2.0) + i) *
              (held && !cat ? 0.30 : 0.10),
            (held ? -0.10 : -0.20) - i * 0.045 + side * 0.06);
      }
    } else if (action === "sleep" || s.sleeping) {
      root.p[1] = -0.43;
      rot(model, "spine", 0, 0, 0.08);
      rot(model, "head", 0, 0, -0.48);
      for (const name of legNames) {
        rot(model, name, 0, 0, name.startsWith("front") ? 0.86 : -0.58);
        const lowerName = name.replace("front", "fore").replace("hind", "shin");
        rot(model, lowerName, 0, 0, -1.25);
      }
      for (let i = 0; i < 4; i++) {
        if (B(model, "tail_" + i)) rot(model, "tail_" + i, 0, 0, -0.20 - i * 0.10);
      }
      doBlink(model, 0, 4.49);
    } else if (action === "groom") {
      rot(model, "head", 0.12, 0.15, -0.62);
      rot(model, "front_l", 0, 0, -1.25);
      rot(model, "fore_l", 0, 0, -0.75);
      rot(model, "front_r", 0, 0, 0.10);
      root.p[1] = -0.12;
    } else if (action === "dance") {
      root.r[1] = baseYaw + Math.sin(tt * 3.4) * 0.42;
      root.p[1] = Math.abs(Math.sin(tt * 4.2)) * 0.15;
      rot(model, "front_l", 0, 0, 0.60 + Math.sin(tt * 4.2) * 0.30);
      rot(model, "front_r", 0, 0, 0.60 - Math.sin(tt * 4.2) * 0.30);
      rot(model, "head", 0, 0, Math.sin(tt * 4.2) * 0.14);
      if (!cat) for (let i = 0; i < 4; i++)
        if (B(model, "tail_" + i)) addRot(model, "tail_" + i, 0, Math.sin(tt * 10) * 0.35, 0);
    } else if (action === "jump" || action === "rear") {
      root.r[2] = -0.52;
      root.p[1] = 0.16 + Math.abs(Math.sin(tt * 4.0)) * 0.10;
      rot(model, "front_l", 0, 0, 0.88);
      rot(model, "front_r", 0, 0, 0.75);
      rot(model, "fore_l", 0, 0, -0.55);
      rot(model, "fore_r", 0, 0, -0.42);
      rot(model, "head", 0, 0, 0.22);
    } else if (action === "think") {
      rot(model, "head", 0.10, gaze * 0.30, 0.18);
      addRot(model, "ear_l", 0, 0, cat ? 0.18 : 0.08);
      root.p[1] = -0.04;
    } else if (s.happy || s.reacting) {
      root.p[1] += Math.abs(Math.sin(tt * 6.0)) * (cat ? 0.055 : 0.085);
      rot(model, "head", 0, 0, 0.10);
      if (!cat) for (let i = 0; i < 4; i++)
        if (B(model, "tail_" + i)) addRot(model, "tail_" + i, 0, Math.sin(tt * 13) * 0.42, 0);
    }
    if (s.angry) {
      root.p[1] = -0.06;
      rot(model, "head", 0, 0, -0.24);
      addRot(model, "ear_l", 0, 0, cat ? -0.48 : -0.20);
      addRot(model, "ear_r", 0, 0, cat ? 0.48 : 0.20);
      for (let i = 0; i < 4; i++)
        if (B(model, "tail_" + i)) addRot(model, "tail_" + i, 0, Math.sin(tt * 16) * 0.35, 0.16);
      if (cat && !lift) {
        // La tavola originale della rabbia è impennata: lo scheletro la
        // segue, così la pelle non viene stirata su una posa diversa.
        root.r[2] = 0.48;
        root.p[1] += 0.14;
        rot(model, "front_l", 0, 0, -0.92);
        rot(model, "front_r", 0, 0, -0.78);
        rot(model, "fore_l", 0, 0, -0.86);
        rot(model, "fore_r", 0, 0, -0.72);
        rot(model, "hind_l", 0, 0, -0.20);
        rot(model, "hind_r", 0, 0, -0.28);
        rot(model, "shin_l", 0, 0, -0.18);
        rot(model, "shin_r", 0, 0, -0.24);
      }
    }
    if (s.turning && !lift) {
      addRot(model, "chest", 0, 0, Math.sin(tt * 8) * 0.035);
      addRot(model, "head", 0, Math.sin(tt * 4) * 0.06, 0);
    }
    if (!reduced && !(action === "sleep" || s.sleeping)) doBlink(model, t, cat ? 0.3 : 1.8);
    root.r[2] += (s.lean || 0) * 0.35;
    model.lastPose = { rootY: root.p[1], yaw: root.r[1], action, lift };
    return model;
  }

  /* ---------------------------------------------------------------- WebGL */
  function makeSphere(lat, lon) {
    const pos = [], norm = [], uv = [], idx = [];
    for (let y = 0; y <= lat; y++) {
      const v = y / lat;
      const phi = v * Math.PI;
      for (let x = 0; x <= lon; x++) {
        const u = x / lon;
        const theta = u * TAU;
        const nx = Math.sin(phi) * Math.cos(theta);
        const ny = Math.cos(phi);
        const nz = Math.sin(phi) * Math.sin(theta);
        pos.push(nx, ny, nz);
        norm.push(nx, ny, nz);
        // v=1 in alto: con UNPACK_FLIP_Y_WEBGL la parte alta dello
        // sprite originale resta in alto anche sulla sfera.
        uv.push(u, 1 - v);
      }
    }
    for (let y = 0; y < lat; y++) {
      for (let x = 0; x < lon; x++) {
        const a = y * (lon + 1) + x;
        const b = a + lon + 1;
        idx.push(a, b, a + 1, b, b + 1, a + 1);
      }
    }
    return { pos, norm, uv, idx };
  }
  function makeCylinder(sides, cone) {
    const pos = [], norm = [], uv = [], idx = [];
    for (let i = 0; i <= sides; i++) {
      const u = i / sides;
      const a = u * TAU;
      const x = Math.cos(a), z = Math.sin(a);
      pos.push(x, -0.5, z, cone ? 0 : x, 0.5, cone ? 0 : z);
      norm.push(x, 0, z, x, 0, z);
      uv.push(u, 0, u, 1);
      if (i < sides) {
        const k = i * 2;
        idx.push(k, k + 1, k + 2, k + 1, k + 3, k + 2);
      }
    }
    // base inferiore: chiude il solido senza buchi nel volume
    const center = pos.length / 3;
    pos.push(0, -0.5, 0);
    norm.push(0, -1, 0);
    uv.push(0.5, 0.5);
    for (let i = 0; i < sides; i++) {
      const a = i / sides * TAU, b = (i + 1) / sides * TAU;
      pos.push(Math.cos(a), -0.5, Math.sin(a), Math.cos(b), -0.5, Math.sin(b));
      norm.push(0, -1, 0, 0, -1, 0);
      uv.push(a / TAU, 0, b / TAU, 0);
      const k = center + 1 + i * 2;
      idx.push(center, k + 1, k);
    }
    return { pos, norm, uv, idx };
  }

  const VERTEX_SHADER = [
    "attribute vec3 aPosition;", "attribute vec3 aNormal;", "attribute vec2 aUV;",
    "uniform mat4 uModel;", "uniform mat4 uViewProj;", "uniform mat3 uNormal;",
    "uniform vec2 uCenter;", "uniform vec2 uOffset;", "uniform float uScale;",
    "uniform vec4 uUVRect; uniform float uFur;",
    "varying vec3 vNormal; varying vec3 vWorld; varying vec2 vUV;",
    "void main(){ float strand = sin(aPosition.x*91.0+aPosition.y*47.0+",
    "   aPosition.z*63.0)*0.5+0.5;",
    " vec3 p = aPosition + aNormal*uFur*0.020*(0.35+0.65*strand);",
    " vec4 w = uModel * vec4(p,1.0);",
    " vWorld = w.xyz; vNormal = normalize(uNormal * aNormal);",
    // Le tavole originali hanno y=0 in alto; WebGL, dopo il flip,
    // usa y=1 in alto. Il ritaglio resta quindi dritto.
    " vUV = vec2(uUVRect.x + aUV.x*uUVRect.z,",
    "            1.0 - uUVRect.y - uUVRect.w + aUV.y*uUVRect.w);",
    " vec4 clip = uViewProj * w;",
    " gl_Position = vec4((clip.xy-uCenter*clip.w)*uScale+uOffset*clip.w,",
    "                     clip.z, clip.w); }"
  ].join("\n");
  const FRAGMENT_SHADER = [
    "precision mediump float;", "uniform vec3 uColor; uniform vec3 uEye;",
    "uniform sampler2D uTexture; uniform float uTexStrength;",
    "uniform float uTint; uniform float uFur;",
    "varying vec3 vNormal; varying vec3 vWorld; varying vec2 vUV;",
    "void main(){ vec3 n = normalize(vNormal);",
    " vec3 lightDir = normalize(vec3(0.45,0.82,0.55));",
    " float diff = max(dot(n,lightDir),0.0);",
    " vec3 viewDir = normalize(uEye-vWorld);",
    " float rim = pow(1.0-max(dot(n,viewDir),0.0),2.2)*0.20;",
    " float spec = pow(max(dot(reflect(-lightDir,n),viewDir),0.0),24.0)*0.20;",
    " vec4 texel = texture2D(uTexture, vUV);",
    " vec3 tex = texel.rgb;",
    " float lum = dot(tex, vec3(0.299,0.587,0.114));",
    " vec3 fur = mix(uColor*(0.46+1.12*lum),",
    "                tex*(0.62+0.38*uColor), 0.55);",
    " fur += (tex-vec3(lum))*0.24;",
    // Le parti ritagliate hanno angoli trasparenti: non devono diventare
    " float texMask = uTexStrength*smoothstep(0.02,0.92,texel.a);",
    // macchie nere né coprire il colore anatomico.
    " vec3 bodyTex = mix(mix(uColor, tex, uTexStrength),",
    "                    mix(uColor, fur, uTexStrength), uTint);",
    " vec3 base = mix(uColor, bodyTex, texMask);",
    " float strands = sin(vWorld.x*173.0+sin(vWorld.y*91.0))*",
    "                  sin(vWorld.z*149.0+vWorld.y*37.0);",
    " base *= 1.0 + strands*0.045*uFur;",
    " float furShade = uFur>0.0 ? strands*0.024*uFur : 0.0;",
    " vec3 col = base*(0.43+0.57*diff)+vec3(rim+spec+furShade);",
    " gl_FragColor = vec4(col,1.0); }"
  ].join("\n");

  class Renderer {
    constructor(canvas, who, options) {
      this.canvas = canvas;
      const opts = options || {};
      this.textureBase = opts.textureBase || global.PENNY_RIG3D_TEXTURE_BASE || "";
      this.textureCache = {};
      this._skinCache = {};
      const gl = canvas.getContext && (canvas.getContext("webgl", {
        alpha: true, antialias: true, premultipliedAlpha: false,
        preserveDrawingBuffer: false
      }) || canvas.getContext("experimental-webgl"));
      if (!gl) throw new Error("WebGL non disponibile");
      this.gl = gl;
      this.program = this._program();
      this.meshes = {
        sphere: this._mesh(makeSphere(11, 16)),
        cylinder: this._mesh(makeCylinder(18, false)),
        cone: this._mesh(makeCylinder(18, true))
      };
      this.model = buildModel(who);
      this.who = who;
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LEQUAL);
      gl.disable(gl.CULL_FACE);
      gl.clearColor(0, 0, 0, 0);
      this._preloadTextures();
    }
    _preloadTextures() {
      for (const b of Object.values(this.model.bones)) {
        if (b.mesh && b.mesh.texture) this._texture(b.mesh.texture);
      }
      const skins = POSE_SKINS[this.who] || POSE_SKINS.buddy;
      for (const source of Object.values(skins)) this._texture({ source });
    }
    _texture(desc) {
      if (!desc || !this.textureBase || typeof global.Image !== "function") return null;
      const key = desc.source;
      if (this.textureCache[key]) return this.textureCache[key];
      const gl = this.gl;
      const entry = { ready: false, texture: gl.createTexture() };
      this.textureCache[key] = entry;
      const image = new global.Image();
      image.onload = () => {
        try {
          gl.bindTexture(gl.TEXTURE_2D, entry.texture);
          gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
          gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA,
                        gl.UNSIGNED_BYTE, image);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
          entry.ready = true;
        } catch (error) {
          // file:// può negare l'upload della texture: resta il volume 3D.
          entry.failed = true;
        }
      };
      image.onerror = () => { entry.failed = true; };
      image.src = this.textureBase.replace(/\/$/, "") + "/" + key + ".png";
      return entry;
    }
    _shader(type, source) {
      const gl = this.gl;
      const sh = gl.createShader(type);
      gl.shaderSource(sh, source);
      gl.compileShader(sh);
      if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS))
        throw new Error(gl.getShaderInfoLog(sh) || "shader non valido");
      return sh;
    }
    _program() {
      const gl = this.gl;
      const p = gl.createProgram();
      gl.attachShader(p, this._shader(gl.VERTEX_SHADER, VERTEX_SHADER));
      gl.attachShader(p, this._shader(gl.FRAGMENT_SHADER, FRAGMENT_SHADER));
      gl.linkProgram(p);
      if (!gl.getProgramParameter(p, gl.LINK_STATUS))
        throw new Error(gl.getProgramInfoLog(p) || "programma non valido");
      gl.useProgram(p);
      this.loc = {
        pos: gl.getAttribLocation(p, "aPosition"),
        norm: gl.getAttribLocation(p, "aNormal"),
        uv: gl.getAttribLocation(p, "aUV"),
        model: gl.getUniformLocation(p, "uModel"),
        vp: gl.getUniformLocation(p, "uViewProj"),
        normal: gl.getUniformLocation(p, "uNormal"),
        color: gl.getUniformLocation(p, "uColor"),
        eye: gl.getUniformLocation(p, "uEye"),
        center: gl.getUniformLocation(p, "uCenter"),
        offset: gl.getUniformLocation(p, "uOffset"),
        scale: gl.getUniformLocation(p, "uScale"),
        uvRect: gl.getUniformLocation(p, "uUVRect"),
        fur: gl.getUniformLocation(p, "uFur"),
        texture: gl.getUniformLocation(p, "uTexture"),
        texStrength: gl.getUniformLocation(p, "uTexStrength"),
        tint: gl.getUniformLocation(p, "uTint")
      };
      gl.enableVertexAttribArray(this.loc.pos);
      gl.enableVertexAttribArray(this.loc.norm);
      gl.enableVertexAttribArray(this.loc.uv);
      gl.uniform1i(this.loc.texture, 0);
      return p;
    }
    _mesh(data) {
      const gl = this.gl;
      const out = { count: data.idx.length };
      out.pos = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, out.pos);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data.pos), gl.STATIC_DRAW);
      out.norm = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, out.norm);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data.norm), gl.STATIC_DRAW);
      out.uv = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, out.uv);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data.uv), gl.STATIC_DRAW);
      out.idx = gl.createBuffer();
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, out.idx);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,
        new Uint16Array(data.idx), gl.STATIC_DRAW);
      return out;
    }
    setCharacter(who) {
      if (who !== this.who) {
        this.model = buildModel(who);
        this.who = who;
        this._skinCache = {};
        this._preloadTextures();
      }
    }
    _worldMatrices() {
      const worlds = {};
      const walk = (b, parent) => {
        const local = mCompose(b.p, b.r, b.bs);
        const world = mMultiply(parent, local);
        worlds[b.name] = world;
        for (const child of b.children) walk(child, world);
      };
      walk(this.model.root, mIdentity());
      return worlds;
    }
    _unitPoints(shape) {
      if (!this._unitCache) this._unitCache = {};
      if (this._unitCache[shape]) return this._unitCache[shape];
      const pts = [];
      if (shape === "sphere") {
        for (const axis of [[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]])
          pts.push(axis);
        const q = 1 / Math.sqrt(3);
        for (const x of [-q, q]) for (const y of [-q, q]) for (const z of [-q, q])
          pts.push([x, y, z]);
      } else if (shape === "cone") {
        pts.push([0, 0.5, 0]);
        for (let i = 0; i < 8; i++) {
          const a = i / 8 * TAU;
          pts.push([Math.cos(a), -0.5, Math.sin(a)]);
        }
      } else {
        for (const y of [-0.5, 0.5]) for (let i = 0; i < 8; i++) {
          const a = i / 8 * TAU;
          pts.push([Math.cos(a), y, Math.sin(a)]);
        }
      }
      this._unitCache[shape] = pts;
      return pts;
    }
    _clip(m, p) {
      const x = p[0], y = p[1], z = p[2];
      return [
        m[0] * x + m[4] * y + m[8] * z + m[12],
        m[1] * x + m[5] * y + m[9] * z + m[13],
        m[2] * x + m[6] * y + m[10] * z + m[14],
        m[3] * x + m[7] * y + m[11] * z + m[15]
      ];
    }
    _screenFrame(worlds, vp, w, h, lifted, falling) {
      let minx = Infinity, maxx = -Infinity, miny = Infinity, maxy = -Infinity;
      for (const b of Object.values(this.model.bones)) {
        if (!b.mesh) continue;
        let mm = mMultiply(worlds[b.name], mTranslate(b.moff[0], b.moff[1], b.moff[2]));
        mm = mMultiply(mm, mScale(b.ms[0], b.ms[1], b.ms[2]));
        const modelView = mMultiply(vp, mm);
        for (const p of this._unitPoints(b.mesh.shape)) {
          const clip = this._clip(modelView, p);
          if (clip[3] <= 0.02) continue;
          const x = clip[0] / clip[3], y = clip[1] / clip[3];
          minx = Math.min(minx, x); maxx = Math.max(maxx, x);
          miny = Math.min(miny, y); maxy = Math.max(maxy, y);
        }
      }
      const ground = this._clip(vp, [0, 0, 0]);
      const groundY = ground[1] / ground[3];
      const desiredY = -1 + 2 * 12 / h;
      if (!isFinite(minx)) return { center: [0, groundY], offset: [0, desiredY], scale: 1 };
      const width = Math.max(0.001, maxx - minx);
      const height = Math.max(0.001, maxy - miny);
      const scale = Math.min(1, (2 * (w - 18) / w) / width,
                                (2 * (h - 18) / h) / height);
      if (lifted && worlds.scruff) {
        // Presa per la collottola: il punto di presa resta in alto e tutto
        // il corpo pende da lì. Non è una sprite centrata nella finestra.
        const grip = this._clip(vp, [worlds.scruff[12], worlds.scruff[13],
                                     worlds.scruff[14]]);
        const gx = grip[0] / grip[3], gy = grip[1] / grip[3];
        const halfSpan = Math.max(0.001, gx - minx, maxx - gx);
        const below = Math.max(0.001, gy - miny);
        const above = Math.max(0.001, maxy - gy);
        const gripScale = Math.min(scale,
          (w - 18) / (w * halfSpan),
          2 * (h - 20) / (h * below),
          20 / (h * above));
        return {
          center: [gx, gy],
          offset: [0, 1 - 2 * 12 / h],
          scale: gripScale
        };
      }
      if (lifted || falling) {
        // In caduta il volume resta intero; non è più appeso alla presa.
        return {
          center: [(minx + maxx) * 0.5, (miny + maxy) * 0.5],
          offset: [0, 0],
          scale
        };
      }
      return {
        center: [(minx + maxx) * 0.5, groundY],
        offset: [0, desiredY],
        scale
      };
    }
    _drawBone(b, parentWorld, vp, eye) {
      const local = mCompose(b.p, b.r, b.bs);
      const world = mMultiply(parentWorld, local);
      if (b.mesh && b.visible) {
        let mm = mMultiply(world, mTranslate(b.moff[0], b.moff[1], b.moff[2]));
        mm = mMultiply(mm, mScale(b.ms[0], b.ms[1], b.ms[2]));
        const mesh = this.meshes[b.mesh.shape] || this.meshes.sphere;
        const gl = this.gl;
        let desc = b.mesh.texture;
        let entry = this._texture(desc);
        if (b.mesh.skin) {
          const skinEntry = this._texture(b.mesh.skin);
          if (skinEntry && skinEntry.ready) {
            desc = b.mesh.skin;
            entry = skinEntry;
          }
        }
        const rect = desc && desc.rect ? desc.rect : [0, 0, 1, 1];
        gl.uniformMatrix4fv(this.loc.model, false, new Float32Array(mm));
        gl.uniformMatrix3fv(this.loc.normal, false,
          new Float32Array(normalMatrix(mm)));
        gl.uniform3fv(this.loc.color, new Float32Array(b.mesh.color));
        gl.uniform4fv(this.loc.uvRect, new Float32Array([
          rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1]
        ]));
        gl.uniform1f(this.loc.fur, desc ? (desc.fur || 0) : 0);
        gl.uniform1f(this.loc.tint, desc ? (desc.tint || 0) : 0);
        gl.uniform1f(this.loc.texStrength, entry && entry.ready ? 1 : 0);
        if (entry && entry.ready) {
          gl.activeTexture(gl.TEXTURE0);
          gl.bindTexture(gl.TEXTURE_2D, entry.texture);
        }
        gl.bindBuffer(gl.ARRAY_BUFFER, mesh.pos);
        gl.vertexAttribPointer(this.loc.pos, 3, gl.FLOAT, false, 0, 0);
        gl.bindBuffer(gl.ARRAY_BUFFER, mesh.norm);
        gl.vertexAttribPointer(this.loc.norm, 3, gl.FLOAT, false, 0, 0);
        gl.bindBuffer(gl.ARRAY_BUFFER, mesh.uv);
        gl.vertexAttribPointer(this.loc.uv, 2, gl.FLOAT, false, 0, 0);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, mesh.idx);
        gl.drawElements(gl.TRIANGLES, mesh.count, gl.UNSIGNED_SHORT, 0);
      }
      for (const child of b.children) this._drawBone(child, world, vp, eye);
    }
    render(state) {
      const gl = this.gl;
      if (gl.isContextLost && gl.isContextLost()) return false;
      const dpr = Math.min(2, global.devicePixelRatio || 1);
      const w = Math.max(2, Math.round((this.canvas.clientWidth || 360) * dpr));
      const h = Math.max(2, Math.round((this.canvas.clientHeight || 400) * dpr));
      if (this.canvas.width !== w || this.canvas.height !== h) {
        this.canvas.width = w; this.canvas.height = h;
      }
      gl.viewport(0, 0, w, h);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.useProgram(this.program);
      applyPose(this.model, state);
      applySkin(this, state);
      const eye = this.who === "penny" ? [3.3, 2.6, 6.4] : [3.4, 2.5, 6.3];
      const target = [0, 1.20, 0];
      const proj = mPerspective(32 * Math.PI / 180, w / h, 0.1, 30);
      const vp = mMultiply(proj, mLookAt(eye, target, [0, 1, 0]));
      gl.uniformMatrix4fv(this.loc.vp, false, new Float32Array(vp));
      gl.uniform3fv(this.loc.eye, new Float32Array(eye));
      const worlds = this._worldMatrices();
      const frame = this._screenFrame(worlds, vp, w, h,
        !!state.lifting, !!state.falling);
      gl.uniform2fv(this.loc.center, new Float32Array(frame.center));
      gl.uniform2fv(this.loc.offset, new Float32Array(frame.offset));
      gl.uniform1f(this.loc.scale, frame.scale);
      this._drawBone(this.model.root, mIdentity(), vp, eye);
      return true;
    }
  }


  /* ------------------------------------------------- renderer senza WebGL
     Stesso scheletro, stessa camera e stesse mesh: cambia solo il pennello.
     Così, anche dove WebGL è disattivato, il personaggio non torna a essere
     una carta che ruota. */
  function hull2(points) {
    const pts = Array.from(new Set(points.map(p => `${p[0].toFixed(3)},${p[1].toFixed(3)}`)))
      .map(s => s.split(",").map(Number)).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    if (pts.length <= 2) return pts;
    const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) -
                               (a[1] - o[1]) * (b[0] - o[0]);
    const lower = [];
    for (const p of pts) {
      while (lower.length >= 2 && cross(lower[lower.length - 2], lower[lower.length - 1], p) <= 0)
        lower.pop();
      lower.push(p);
    }
    const upper = [];
    for (let i = pts.length - 1; i >= 0; i--) {
      const p = pts[i];
      while (upper.length >= 2 && cross(upper[upper.length - 2], upper[upper.length - 1], p) <= 0)
        upper.pop();
      upper.push(p);
    }
    return lower.slice(0, -1).concat(upper.slice(0, -1));
  }
  function cssColor(c, factor) {
    const f = factor === undefined ? 1 : factor;
    return `rgb(${Math.max(0, Math.min(255, Math.round(c[0] * 255 * f)))},` +
           `${Math.max(0, Math.min(255, Math.round(c[1] * 255 * f)))},` +
           `${Math.max(0, Math.min(255, Math.round(c[2] * 255 * f)))})`;
  }

  class SoftRenderer {
    constructor(canvas, who, options) {
      const ctx = canvas.getContext && canvas.getContext("2d", { alpha: true });
      if (!ctx) throw new Error("canvas 2D non disponibile");
      const opts = options || {};
      this.canvas = canvas;
      this.ctx = ctx;
      this.who = who || "nina";
      this.textureBase = opts.textureBase || global.PENNY_RIG3D_TEXTURE_BASE || "";
      this.textureCache = {};
      this._skinCache = {};
      this.model = buildModel(this.who);
      this.kind = "canvas2d";
      this._preloadTextures();
    }
    _preloadTextures() {
      for (const b of Object.values(this.model.bones)) {
        if (b.mesh && b.mesh.texture) this._texture(b.mesh.texture);
      }
      const skins = POSE_SKINS[this.who] || POSE_SKINS.buddy;
      for (const source of Object.values(skins)) this._texture({ source });
    }
    _texture(desc) {
      if (!desc || !this.textureBase || typeof global.Image !== "function") return null;
      const key = desc.source;
      if (this.textureCache[key]) return this.textureCache[key];
      const entry = { ready: false, image: new global.Image() };
      entry.image.onload = () => { entry.ready = true; };
      entry.image.onerror = () => { entry.failed = true; };
      this.textureCache[key] = entry;
      entry.image.src = this.textureBase.replace(/\/$/, "") + "/" + key + ".png";
      return entry;
    }
    setCharacter(who) {
      if (who !== this.who) {
        this.model = buildModel(who);
        this.who = who;
        this._skinCache = {};
        this._preloadTextures();
      }
    }
    _worldMatrices() {
      const worlds = {};
      const walk = (b, parent) => {
        const world = mMultiply(parent, mCompose(b.p, b.r, b.bs));
        worlds[b.name] = world;
        for (const child of b.children) walk(child, world);
      };
      walk(this.model.root, mIdentity());
      return worlds;
    }
    _clip(m, p) {
      const x = p[0], y = p[1], z = p[2];
      return [
        m[0] * x + m[4] * y + m[8] * z + m[12],
        m[1] * x + m[5] * y + m[9] * z + m[13],
        m[2] * x + m[6] * y + m[10] * z + m[14],
        m[3] * x + m[7] * y + m[11] * z + m[15]
      ];
    }
    _project(vp, frame, m, p, w, h) {
      const clip = this._clip(mMultiply(vp, m), p);
      if (clip[3] <= 0.02) return null;
      const nx = (clip[0] / clip[3] - frame.center[0]) * frame.scale + frame.offset[0];
      const ny = (clip[1] / clip[3] - frame.center[1]) * frame.scale + frame.offset[1];
      return [(nx * 0.5 + 0.5) * w, (0.5 - ny * 0.5) * h, clip[3]];
    }
    _unitPoints(shape) {
      const pts = [];
      if (shape === "sphere") {
        for (const a of [[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]]) pts.push(a);
        const q = 1 / Math.sqrt(3);
        for (const x of [-q,q]) for (const y of [-q,q]) for (const z of [-q,q]) pts.push([x,y,z]);
      } else if (shape === "cone") {
        pts.push([0,0.5,0]);
        for (let i = 0; i < 12; i++) {
          const a = i / 12 * TAU;
          pts.push([Math.cos(a), -0.5, Math.sin(a)]);
        }
      } else {
        for (const y of [-0.5,0.5]) for (let i = 0; i < 12; i++) {
          const a = i / 12 * TAU;
          pts.push([Math.cos(a), y, Math.sin(a)]);
        }
      }
      return pts;
    }
    _frame(worlds, vp, w, h, lifted, falling) {
      let minx = Infinity, maxx = -Infinity, miny = Infinity, maxy = -Infinity;
      for (const b of Object.values(this.model.bones)) {
        if (!b.mesh) continue;
        let mm = mMultiply(worlds[b.name], mTranslate(b.moff[0], b.moff[1], b.moff[2]));
        mm = mMultiply(mm, mScale(b.ms[0], b.ms[1], b.ms[2]));
        const modelView = mMultiply(vp, mm);
        for (const p of this._unitPoints(b.mesh.shape)) {
          const clip = this._clip(modelView, p);
          if (clip[3] <= 0.02) continue;
          const x = clip[0] / clip[3], y = clip[1] / clip[3];
          minx = Math.min(minx, x); maxx = Math.max(maxx, x);
          miny = Math.min(miny, y); maxy = Math.max(maxy, y);
        }
      }
      const ground = this._clip(vp, [0,0,0]);
      const groundY = ground[1] / ground[3];
      const desiredY = -1 + 2 * 12 / h;
      if (!isFinite(minx)) return { center: [0,groundY], offset: [0,desiredY], scale: 1 };
      const width = Math.max(0.001, maxx - minx), height = Math.max(0.001, maxy - miny);
      const scale = Math.min(1, (2 * (w - 18) / w) / width,
                                (2 * (h - 18) / h) / height);
      if (lifted && worlds.scruff) {
        const grip = this._clip(vp, [worlds.scruff[12], worlds.scruff[13],
                                     worlds.scruff[14]]);
        const gx = grip[0] / grip[3], gy = grip[1] / grip[3];
        const halfSpan = Math.max(0.001, gx - minx, maxx - gx);
        const below = Math.max(0.001, gy - miny);
        const above = Math.max(0.001, maxy - gy);
        const gripScale = Math.min(scale,
          (w - 18) / (w * halfSpan),
          2 * (h - 20) / (h * below),
          20 / (h * above));
        return { center: [gx, gy], offset: [0, 1 - 2 * 12 / h],
                 scale: gripScale };
      }
      if (lifted || falling) {
        return { center: [(minx + maxx) * 0.5, (miny + maxy) * 0.5],
                 offset: [0, 0], scale };
      }
      return { center: [(minx + maxx) * 0.5, groundY], offset: [0, desiredY], scale };
    }
    _meshShape(world, b, vp, frame, w, h) {
      const mm = mMultiply(mMultiply(world,
        mTranslate(b.moff[0], b.moff[1], b.moff[2])),
        mScale(b.ms[0], b.ms[1], b.ms[2]));
      const center = this._project(vp, frame, mm, [0,0,0], w, h);
      if (!center) return null;
      if (b.mesh.shape === "sphere") {
        const vectors = [];
        for (const axis of [[1,0,0],[0,1,0],[0,0,1]]) {
          const p = this._project(vp, frame, mm, axis, w, h);
          if (p) vectors.push([p[0] - center[0], p[1] - center[1]]);
        }
        if (vectors.length !== 3) return null;
        const a = vectors.reduce((s,v) => s + v[0]*v[0], 0);
        const bb = vectors.reduce((s,v) => s + v[0]*v[1], 0);
        const d = vectors.reduce((s,v) => s + v[1]*v[1], 0);
        const l00 = Math.sqrt(Math.max(1e-8, a));
        const l10 = bb / l00;
        const l11 = Math.sqrt(Math.max(1e-8, d - l10 * l10));
        const points = [];
        for (let i = 0; i < 32; i++) {
          const angle = i / 32 * TAU, u = Math.cos(angle), v = Math.sin(angle);
          points.push([center[0] + l00 * u, center[1] + l10 * u + l11 * v]);
        }
        return { center, points, sphere: true };
      }
      const points = [];
      for (const p of this._unitPoints(b.mesh.shape)) {
        const q = this._project(vp, frame, mm, p, w, h);
        if (q) points.push([q[0], q[1]]);
      }
      if (points.length < 3) return null;
      return { center, points: hull2(points), sphere: false };
    }
    _paint(item) {
      const ctx = this.ctx, points = item.points, c = item.color;
      if (points.length < 3) return;
      const xs = points.map(p => p[0]), ys = points.map(p => p[1]);
      const left = Math.min(...xs), right = Math.max(...xs);
      const top = Math.min(...ys), bottom = Math.max(...ys);
      ctx.beginPath();
      ctx.moveTo(points[0][0], points[0][1]);
      for (let i = 1; i < points.length; i++) ctx.lineTo(points[i][0], points[i][1]);
      ctx.closePath();
      let fill = cssColor(c);
      if (item.sphere && ctx.createRadialGradient) {
        const g = ctx.createRadialGradient(
          left + (right-left)*0.34, top + (bottom-top)*0.28, 1,
          left + (right-left)*0.45, top + (bottom-top)*0.45,
          Math.max(right-left, bottom-top)*0.72);
        g.addColorStop(0, cssColor(c, 1.24));
        g.addColorStop(0.46, cssColor(c, 1.0));
        g.addColorStop(1, cssColor(c, 0.52));
        fill = g;
      } else if (ctx.createLinearGradient) {
        const g = ctx.createLinearGradient(left, top, right, bottom);
        g.addColorStop(0, cssColor(c, 1.20));
        g.addColorStop(0.52, cssColor(c, 0.96));
        g.addColorStop(1, cssColor(c, 0.55));
        fill = g;
      }
      ctx.fillStyle = fill;
      ctx.strokeStyle = cssColor(c, 0.44);
      ctx.lineWidth = 0.75;
      ctx.fill();
      ctx.stroke();
      // La pelle arriva dalle tavole originali; il solido 3D sotto resta
      // come riserva finché l'immagine non è pronta e nelle trasparenze.
      const desc = item.texture;
      const entry = this._texture(desc);
      if (entry && entry.ready && ctx.save && ctx.clip && ctx.drawImage) {
        const img = entry.image;
        const iw = img.naturalWidth || img.width;
        const ih = img.naturalHeight || img.height;
        const r = desc.rect || [0, 0, 1, 1];
        const sx = r[0] * iw, sy = r[1] * ih;
        const sw = Math.max(1, (r[2] - r[0]) * iw);
        const sh = Math.max(1, (r[3] - r[1]) * ih);
        ctx.save();
        ctx.clip();
        ctx.globalAlpha = desc.skin ? 1.0 : (desc.tint ? 0.96 : 0.90);
        if (desc.tint) ctx.globalCompositeOperation = "luminosity";
        ctx.drawImage(img, sx, sy, sw, sh, left, top,
                      Math.max(1, right - left), Math.max(1, bottom - top));
        ctx.restore();
      }
    }
    render(state) {
      const dpr = Math.min(2, global.devicePixelRatio || 1);
      const w = Math.max(2, Math.round((this.canvas.clientWidth || 360) * dpr));
      const h = Math.max(2, Math.round((this.canvas.clientHeight || 400) * dpr));
      if (this.canvas.width !== w || this.canvas.height !== h) {
        this.canvas.width = w; this.canvas.height = h;
      }
      const ctx = this.ctx;
      ctx.clearRect(0, 0, w, h);
      applyPose(this.model, state);
      applySkin(this, state);
      const eye = this.who === "penny" ? [3.3,2.6,6.4] : [3.4,2.5,6.3];
      const proj = mPerspective(32 * Math.PI / 180, w / h, 0.1, 30);
      const vp = mMultiply(proj, mLookAt(eye, [0,1.20,0], [0,1,0]));
      const worlds = this._worldMatrices();
      const frame = this._frame(worlds, vp, w, h,
        !!state.lifting, !!state.falling);
      const draw = [];
      for (const b of Object.values(this.model.bones)) {
        if (!b.mesh || b.visible === false) continue;
        const shape = this._meshShape(worlds[b.name], b, vp, frame, w, h);
        if (shape) {
          let texture = b.mesh.texture;
          if (b.mesh.skin) {
            const skinEntry = this._texture(b.mesh.skin);
            if (skinEntry && skinEntry.ready) texture = b.mesh.skin;
          }
          draw.push({ depth: shape.center[2], points: shape.points,
                      color: b.mesh.color, sphere: shape.sphere, texture });
        }
      }
      draw.sort((a,b) => b.depth - a.depth);
      for (const item of draw) this._paint(item);
      return true;
    }
  }

  function create(canvas, who, options) {
    try {
      return new Renderer(canvas, who || "nina", options);
    } catch (webglError) {
      try {
        return new SoftRenderer(canvas, who || "nina", options);
      } catch (e) {
        if (global.console && console.debug)
          console.debug("Penny 3D:", (e && e.message) || webglError || e);
        return null;
      }
    }
  }

  global.PennyRig3D = {
    version: 1,
    buildModel,
    applyPose,
    modelBottom(model) {
      const worlds = {};
      (function walk(b, parent) {
        const world = mMultiply(parent, mCompose(b.p, b.r, b.bs));
        worlds[b.name] = world;
        b.children.forEach(c => walk(c, world));
      })(model.root, mIdentity());
      let bottom = Infinity;
      for (const b of Object.values(model.bones)) {
        if (!b.mesh) continue;
        const mm = mMultiply(mMultiply(worlds[b.name],
          mTranslate(b.moff[0], b.moff[1], b.moff[2])),
          mScale(b.ms[0], b.ms[1], b.ms[2]));
        for (const shape of [b.mesh.shape]) {
          const pts = shape === "cone" ? [[0,.5,0],[0,-.5,0]] :
                      shape === "cylinder" ? [[0,-.5,0],[0,.5,0]] :
                      [[0,-1,0],[0,1,0]];
          for (const p of pts) {
            const q = [
              mm[0]*p[0]+mm[4]*p[1]+mm[8]*p[2]+mm[12],
              mm[1]*p[0]+mm[5]*p[1]+mm[9]*p[2]+mm[13],
              mm[2]*p[0]+mm[6]*p[1]+mm[10]*p[2]+mm[14]
            ];
            bottom = Math.min(bottom, q[1]);
          }
        }
      }
      return bottom;
    },
    create,
    SoftRenderer,
    matrices: { mIdentity, mMultiply, mCompose, mPerspective, mLookAt },
    shapes: { sphere: makeSphere, cylinder: makeCylinder }
  };
})(typeof window !== "undefined" ? window : globalThis);