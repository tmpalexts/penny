/*
 * Penny & Friends — modello 3D originale e scheletro gerarchico.
 *
 * Nessuna libreria o modello di terzi: le tavole originali diventano mesh
 * continue con UV, profondità e pesi scheletrici. Pelo, espressione, occhi
 * e muso arrivano dal disegno originale, ma il risultato è un vero modello
 * volumetrico che può voltarsi, penzolare e deformarsi senza effetto carta.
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
        root.r[1] = baseYaw + Math.sin(tt * 2.8) * 0.72;
        root.p[1] = Math.abs(Math.sin(tt * 5.2)) * 0.27;
        root.r[2] = Math.sin(tt * 5.2) * 0.10;
        rot(model, "arm_l", -1.2, 0, -1.05 + Math.sin(tt * 5.2) * 0.30);
        rot(model, "arm_r", -1.2, 0, 1.05 - Math.sin(tt * 5.2) * 0.30);
        rot(model, "body", 0, 0, Math.sin(tt * 4.2) * 0.22);
        addRot(model, "star", 0, tt * 2.8, 0);
      } else if (action === "play") {
        root.p[1] = Math.abs(Math.sin(tt * 6.0)) * 0.28;
        root.r[2] = Math.sin(tt * 6.0) * 0.14;
        rot(model, "arm_l", -1.15, 0, -0.95);
        rot(model, "arm_r", -1.15, 0, 0.95);
        rot(model, "head", -0.10, gaze * 0.25, 0.12);
        addRot(model, "star", 0.4, tt * 3.0, 0.3);
      } else if (action === "jump" || action === "rear") {
        root.p[1] = 0.24 + Math.abs(Math.sin(tt * 4.0)) * 0.18;
        root.r[2] = -0.16;
        rot(model, "arm_l", -1.15, 0, -0.90);
        rot(model, "arm_r", -1.15, 0, 0.90);
        rot(model, "body", 0, 0, -0.16);
      } else if (action === "groom" || action === "think") {
        const wash = action === "groom" ? Math.sin(tt * 6.0) : 0;
        rot(model, "head", 0.10, gaze * 0.25,
            action === "groom" ? -0.48 + wash * 0.08 : 0.18);
        addRot(model, "arm_l", 0, 0, action === "groom" ? -0.95 + wash * 0.22 : -0.65);
        if (action === "groom") addRot(model, "star", 0.2, 0, -wash * 0.18);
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
      // Si lecca davvero una zampa e poi l'altra: gesto di pulizia, non
      // una posa accucciata simile al sonno.
      const lick = Math.sin(tt * 5.4);
      const leftPaw = lick >= 0;
      root.p[1] = -0.07;
      rot(model, "head", 0.18, leftPaw ? 0.30 : -0.30, -0.66);
      rot(model, "front_l", 0, 0, leftPaw ? -1.72 : -0.16);
      rot(model, "fore_l", 0, 0, leftPaw ? -1.12 : -0.10);
      rot(model, "front_r", 0, 0, leftPaw ? 0.10 : -1.72);
      rot(model, "fore_r", 0, 0, leftPaw ? -0.10 : -1.12);
      rot(model, "hind_l", 0, 0, -0.24);
      rot(model, "hind_r", 0, 0, -0.18);
      if (!cat) for (let i = 0; i < 4; i++)
        if (B(model, "tail_" + i)) addRot(model, "tail_" + i, 0, Math.sin(tt * 7) * 0.20, 0);
    } else if (action === "dance") {
      root.r[1] = baseYaw + Math.sin(tt * 3.4) * 0.68;
      root.p[1] = Math.abs(Math.sin(tt * 5.0)) * 0.25;
      root.r[2] = Math.sin(tt * 5.0) * 0.13;
      rot(model, "front_l", 0, 0, 0.82 + Math.sin(tt * 5.0) * 0.42);
      rot(model, "front_r", 0, 0, 0.82 - Math.sin(tt * 5.0) * 0.42);
      rot(model, "fore_l", 0, 0, -0.48);
      rot(model, "fore_r", 0, 0, -0.48);
      rot(model, "head", 0, 0, Math.sin(tt * 5.0) * 0.22);
      if (!cat) for (let i = 0; i < 4; i++)
        if (B(model, "tail_" + i)) addRot(model, "tail_" + i, 0, Math.sin(tt * 12) * 0.48, 0);
    } else if (action === "play") {
      const pounce = Math.abs(Math.sin(tt * 5.8));
      root.p[1] = pounce * 0.26;
      root.r[2] = -0.16 + pounce * 0.20;
      rot(model, "front_l", 0, 0, -0.90 - pounce * 0.35);
      rot(model, "front_r", 0, 0, -0.62 - pounce * 0.30);
      rot(model, "fore_l", 0, 0, -0.70);
      rot(model, "fore_r", 0, 0, -0.52);
      rot(model, "hind_l", 0, 0, -0.42);
      rot(model, "hind_r", 0, 0, -0.52);
      rot(model, "head", 0, gaze * 0.25, 0.18);
    } else if (action === "jump" || action === "rear") {
      root.r[2] = -0.42;
      root.p[1] = 0.20 + Math.abs(Math.sin(tt * 4.0)) * (s.jumping ? 0.22 : 0.14);
      rot(model, "front_l", 0, 0, 0.98);
      rot(model, "front_r", 0, 0, 0.85);
      rot(model, "fore_l", 0, 0, -0.72);
      rot(model, "fore_r", 0, 0, -0.60);
      rot(model, "head", 0, 0, 0.28);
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


  /* ------------------------------------------------------- mesh 3D reali
     Ogni personaggio è una superficie continua con UV e pesi scheletrici.
     La geometria arriva dalle silhouette originali gonfiate in volume;
     non ci sono tavole appoggiate a cubi/sfere né solidi senza pelle. */
  const ASSET_DATA = global.PENNY_RIG3D_ASSET_DATA || {};
  const ASSET_CACHE = {};
  const CAMERA_EYE = [6.5, 2.4, 0.0];
  const CAMERA_TARGET = [0, 1.2, 0];

  function textureBasesFor(options) {
    const found = [];
    const add = value => {
      if (Array.isArray(value)) value.forEach(add);
      else if (typeof value === "string" && value) found.push(value);
    };
    add(options && options.textureBases);
    add(options && options.textureBase);
    add(global.PENNY_RIG3D_TEXTURE_BASES);
    add(global.PENNY_RIG3D_TEXTURE_BASE);
    return [...new Set(found)];
  }

  function textureURL(base, name) {
    return base.replace(/\/$/, "") + "/" + name + ".png";
  }

  function skinNameForState(state) {
    const s = state || {};
    if (s.lifting || s.falling) return "dangle";
    if (s.angry) return "angry";
    return "base";
  }

  function worldMatricesFor(model) {
    const worlds = {};
    (function walk(b, parent) {
      const world = mMultiply(parent, mCompose(b.p, b.r, b.bs));
      worlds[b.name] = world;
      b.children.forEach(c => walk(c, world));
    })(model.root, mIdentity());
    return worlds;
  }

  function rigidInverse(m) {
    // Le ossa non hanno scale non uniformi: inversa rigida stabile.
    return [
      m[0], m[4], m[8], 0,
      m[1], m[5], m[9], 0,
      m[2], m[6], m[10], 0,
      -(m[0] * m[12] + m[1] * m[13] + m[2] * m[14]),
      -(m[4] * m[12] + m[5] * m[13] + m[6] * m[14]),
      -(m[8] * m[12] + m[9] * m[13] + m[10] * m[14]), 1
    ];
  }

  function decodeBase64(text) {
    if (typeof global.atob === "function") {
      const binary = global.atob(text);
      const bytes = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
      return bytes.buffer;
    }
    if (typeof Buffer !== "undefined") {
      const b = Buffer.from(text, "base64");
      return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength);
    }
    return null;
  }

  function parseP3D(buffer) {
    const bytes = new Uint8Array(buffer);
    if (bytes.length < 12 || String.fromCharCode(bytes[0], bytes[1],
        bytes[2], bytes[3]) !== "P3D1") return null;
    const view = new DataView(buffer);
    const headerLength = view.getUint32(4, true);
    const decoder = typeof TextDecoder !== "undefined"
      ? new TextDecoder("utf-8") : null;
    let headerText;
    if (decoder) {
      headerText = decoder.decode(new Uint8Array(buffer, 8, headerLength));
    } else {
      headerText = decodeURIComponent(escape(String.fromCharCode.apply(
        null, new Uint8Array(buffer, 8, headerLength))));
    }
    const header = JSON.parse(headerText);
    let offset = 8 + headerLength;
    const n = header.vertices;
    const floatArray = count => {
      const out = new Float32Array(buffer, offset, count);
      offset += count * 4;
      return out;
    };
    const byteArray = count => {
      const out = new Uint8Array(buffer, offset, count);
      offset += count;
      return out;
    };
    const shortArray = count => {
      const out = new Uint16Array(buffer, offset, count);
      offset += count * 2;
      return out;
    };
    const positions = floatArray(n * 3);
    const normals = floatArray(n * 3);
    const uvs = floatArray(n * 2);
    const boneIndices = byteArray(n * 4);
    const boneWeights = byteArray(n * 4);
    const frontIndices = shortArray(header.front_triangles * 3);
    const backIndices = shortArray(header.back_triangles * 3);
    return { header, positions, normals, uvs, boneIndices, boneWeights,
             frontIndices, backIndices };
  }

  function getAsset(who, state) {
    const key = `${who}_${state}`;
    if (ASSET_CACHE[key] !== undefined) return ASSET_CACHE[key];
    const encoded = ASSET_DATA[key];
    if (!encoded) {
      ASSET_CACHE[key] = null;
      return null;
    }
    const buffer = decodeBase64(encoded);
    ASSET_CACHE[key] = buffer ? parseP3D(buffer) : null;
    return ASSET_CACHE[key];
  }

  function assetBind(asset) {
    if (asset._bind) return asset._bind;
    const model = buildModel(asset.header.who);
    applyPose(model, Object.assign({}, asset.header.reference));
    const worlds = worldMatricesFor(model);
    const inverse = {};
    for (const name of asset.header.bones) {
      if (worlds[name]) inverse[name] = rigidInverse(worlds[name]);
    }
    asset._bind = { worlds, inverse };
    return asset._bind;
  }

  function skinAsset(renderer, asset, worlds) {
    const bind = assetBind(asset);
    const names = asset.header.bones;
    const matrices = new Float32Array(names.length * 16);
    for (let i = 0; i < names.length; i++) {
      const current = worlds[names[i]];
      const inv = bind.inverse[names[i]];
      const m = current && inv ? mMultiply(current, inv) : mIdentity();
      matrices.set(m, i * 16);
    }
    const count = asset.header.vertices;
    const positions = !renderer._positions || renderer._positions.length !== count * 3
      ? new Float32Array(count * 3) : renderer._positions;
    const normals = !renderer._normals || renderer._normals.length !== count * 3
      ? new Float32Array(count * 3) : renderer._normals;
    const src = asset.positions, srcN = asset.normals;
    const indices = asset.boneIndices, weights = asset.boneWeights;
    for (let i = 0; i < count; i++) {
      const p = i * 3, b = i * 4;
      const x = src[p], y = src[p + 1], z = src[p + 2];
      const nx = srcN[p], ny = srcN[p + 1], nz = srcN[p + 2];
      let ox = 0, oy = 0, oz = 0, onx = 0, ony = 0, onz = 0;
      for (let k = 0; k < 4; k++) {
        const weight = weights[b + k] / 255;
        if (weight <= 0) continue;
        const m = matrices.subarray(indices[b + k] * 16,
                                    indices[b + k] * 16 + 16);
        ox += weight * (m[0] * x + m[4] * y + m[8] * z + m[12]);
        oy += weight * (m[1] * x + m[5] * y + m[9] * z + m[13]);
        oz += weight * (m[2] * x + m[6] * y + m[10] * z + m[14]);
        onx += weight * (m[0] * nx + m[4] * ny + m[8] * nz);
        ony += weight * (m[1] * nx + m[5] * ny + m[9] * nz);
        onz += weight * (m[2] * nx + m[6] * ny + m[10] * nz);
      }
      positions[p] = ox; positions[p + 1] = oy; positions[p + 2] = oz;
      const length = Math.hypot(onx, ony, onz) || 1;
      normals[p] = onx / length; normals[p + 1] = ony / length;
      normals[p + 2] = onz / length;
    }
    renderer._positions = positions;
    renderer._normals = normals;
    return positions;
  }

  function projectVertices(positions, vp, w, h) {
    const count = positions.length / 3;
    const projected = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      const p = i * 3;
      const x = positions[p], y = positions[p + 1], z = positions[p + 2];
      const cx = vp[0] * x + vp[4] * y + vp[8] * z + vp[12];
      const cy = vp[1] * x + vp[5] * y + vp[9] * z + vp[13];
      const cw = vp[3] * x + vp[7] * y + vp[11] * z + vp[15];
      const d = Math.max(0.02, cw);
      projected[p] = cx / d;
      projected[p + 1] = cy / d;
      projected[p + 2] = cw;
    }
    return projected;
  }

  function screenFrame(positions, worlds, vp, w, h, lifted, falling) {
    let minx = Infinity, maxx = -Infinity, miny = Infinity, maxy = -Infinity;
    for (let i = 0; i < positions.length; i += 3) {
      const x = positions[i], y = positions[i + 1], z = positions[i + 2];
      const cx = vp[0] * x + vp[4] * y + vp[8] * z + vp[12];
      const cy = vp[1] * x + vp[5] * y + vp[9] * z + vp[13];
      const cw = vp[3] * x + vp[7] * y + vp[11] * z + vp[15];
      if (cw <= 0.02) continue;
      const nx = cx / cw, ny = cy / cw;
      minx = Math.min(minx, nx); maxx = Math.max(maxx, nx);
      miny = Math.min(miny, ny); maxy = Math.max(maxy, ny);
    }
    const ground = [vp[12] / vp[15], vp[13] / vp[15]];
    const desiredY = -1 + 2 * 12 / h;
    if (!isFinite(minx)) {
      return { center: [0, ground[1]], offset: [0, desiredY], scale: 1 };
    }
    const width = Math.max(0.001, maxx - minx);
    const height = Math.max(0.001, maxy - miny);
    let scale = Math.min(1, (2 * (w - 18) / w) / width,
                            (2 * (h - 18) / h) / height);
    if (lifted && worlds.scruff) {
      const m = worlds.scruff;
      const x = m[12], y = m[13], z = m[14];
      const gx = (vp[0] * x + vp[4] * y + vp[8] * z + vp[12]) /
                 (vp[3] * x + vp[7] * y + vp[11] * z + vp[15]);
      const gy = (vp[1] * x + vp[5] * y + vp[9] * z + vp[13]) /
                 (vp[3] * x + vp[7] * y + vp[11] * z + vp[15]);
      const halfSpan = Math.max(0.001, gx - minx, maxx - gx);
      const below = Math.max(0.001, gy - miny);
      const above = Math.max(0.001, maxy - gy);
      scale = Math.min(scale, (w - 18) / (w * halfSpan),
        2 * (h - 20) / (h * below), 20 / (h * above));
      return { center: [gx, gy], offset: [0, 1 - 2 * 12 / h], scale };
    }
    if (lifted || falling) {
      return { center: [(minx + maxx) * 0.5, (miny + maxy) * 0.5],
               offset: [0, 0], scale };
    }
    return { center: [(minx + maxx) * 0.5, ground[1]],
             offset: [0, desiredY], scale };
  }

  const VERTEX_SHADER = [
    "attribute vec3 aPosition; attribute vec3 aNormal; attribute vec2 aUV;",
    "uniform mat4 uViewProj; uniform vec2 uCenter; uniform vec2 uOffset;",
    "uniform float uScale; uniform vec4 uUVRect;",
    "varying vec3 vNormal; varying vec3 vWorld; varying vec2 vUV;",
    "void main(){",
    " vec4 w = vec4(aPosition,1.0);",
    " vWorld = aPosition; vNormal = aNormal;",
    " vUV = vec2(uUVRect.x + aUV.x*uUVRect.z,",
    "   1.0-uUVRect.y-uUVRect.w+aUV.y*uUVRect.w);",
    " vec4 clip = uViewProj*w;",
    " gl_Position = vec4((clip.xy-uCenter*clip.w)*uScale+",
    "   uOffset*clip.w,clip.z,clip.w); }"
  ].join("\n");
  const FRAGMENT_SHADER = [
    "precision mediump float; uniform sampler2D uTexture;",
    "uniform vec3 uEye; uniform float uTexStrength;",
    "uniform float uTint; uniform float uFur; uniform float uAngry;",
    "varying vec3 vNormal; varying vec3 vWorld; varying vec2 vUV;",
    "void main(){",
    " vec4 texel = texture2D(uTexture,vUV);",
    " if(texel.a < 0.45) discard;",
    " vec3 n = normalize(vNormal);",
    " vec3 lightDir = normalize(vec3(0.35,0.78,0.52));",
    " vec3 viewDir = normalize(uEye-vWorld);",
    " float diff = max(dot(n,lightDir),0.0);",
    " float hemi = 0.5+0.5*n.y;",
    " float rim = pow(1.0-max(dot(n,viewDir),0.0),2.4);",
    " float strand = sin(vWorld.x*173.0+sin(vWorld.y*91.0))*",
    "   sin(vWorld.z*149.0+vWorld.y*37.0);",
    " vec3 albedo = texel.rgb*uTexStrength;",
    " vec3 col = albedo*(0.62+0.38*diff+0.10*hemi);",
    " col = mix(col, col*vec3(1.18,0.54,0.44)+vec3(0.10,0.0,0.0),",
    "   clamp(uAngry,0.0,1.0)*0.52);",
    " col *= 1.0+strand*0.035*uFur;",
    " col += rim*0.10*vec3(1.0,0.92,0.82)*uFur;",
    " float spec = pow(max(dot(reflect(-lightDir,n),viewDir),0.0),32.0);",
    " col += spec*0.10;",
    " gl_FragColor = vec4(col,1.0); }"
  ].join("\n");

  class Renderer {
    constructor(canvas, who, options) {
      this.canvas = canvas;
      const opts = options || {};
      this.textureBases = textureBasesFor(opts);
      this.textureBase = this.textureBases[0] || "";
      this.textureCache = {};
      const gl = canvas.getContext && (canvas.getContext("webgl", {
        alpha: true, antialias: true, premultipliedAlpha: false,
        preserveDrawingBuffer: false
      }) || canvas.getContext("experimental-webgl"));
      if (!gl) throw new Error("WebGL non disponibile");
      this.gl = gl;
      this.program = this._program();
      this.model = buildModel(who);
      this.who = who;
      this._glMeshes = {};
      gl.enable(gl.DEPTH_TEST);
      gl.depthFunc(gl.LEQUAL);
      gl.disable(gl.CULL_FACE);
      gl.clearColor(0, 0, 0, 0);
      this._preloadTextures();
    }
    _preloadTextures() {
      for (const state of ["base", "dangle", "angry"]) {
        const asset = getAsset(this.who, state);
        if (!asset) continue;
        this._texture(asset.header.front_texture);
        this._texture(asset.header.back_texture);
        if (asset.header.blink_texture) this._texture(asset.header.blink_texture);
      }
    }
    _texture(name) {
      if (!name || !this.textureBases.length || typeof global.Image !== "function") return null;
      if (this.textureCache[name]) return this.textureCache[name];
      const gl = this.gl;
      const entry = { ready: false, failed: false, sourceIndex: 0,
                      texture: gl.createTexture() };
      this.textureCache[name] = entry;
      const image = new global.Image();
      const loadSource = index => {
        entry.sourceIndex = index;
        image.src = textureURL(this.textureBases[index], name);
      };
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
          entry.failed = false;
        } catch (error) {
          entry.failed = true;
        }
      };
      image.onerror = () => {
        if (entry.sourceIndex + 1 < this.textureBases.length) {
          loadSource(entry.sourceIndex + 1);
        } else {
          entry.failed = true;
        }
      };
      loadSource(0);
      return entry;
    }
    _shader(type, source) {
      const gl = this.gl;
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS))
        throw new Error(gl.getShaderInfoLog(shader) || "shader non valido");
      return shader;
    }
    _program() {
      const gl = this.gl;
      const program = gl.createProgram();
      gl.attachShader(program, this._shader(gl.VERTEX_SHADER, VERTEX_SHADER));
      gl.attachShader(program, this._shader(gl.FRAGMENT_SHADER, FRAGMENT_SHADER));
      gl.linkProgram(program);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS))
        throw new Error(gl.getProgramInfoLog(program) || "programma non valido");
      gl.useProgram(program);
      this.loc = {
        pos: gl.getAttribLocation(program, "aPosition"),
        norm: gl.getAttribLocation(program, "aNormal"),
        uv: gl.getAttribLocation(program, "aUV"),
        vp: gl.getUniformLocation(program, "uViewProj"),
        eye: gl.getUniformLocation(program, "uEye"),
        center: gl.getUniformLocation(program, "uCenter"),
        offset: gl.getUniformLocation(program, "uOffset"),
        scale: gl.getUniformLocation(program, "uScale"),
        uvRect: gl.getUniformLocation(program, "uUVRect"),
        fur: gl.getUniformLocation(program, "uFur"),
        texture: gl.getUniformLocation(program, "uTexture"),
        texStrength: gl.getUniformLocation(program, "uTexStrength"),
        tint: gl.getUniformLocation(program, "uTint"),
        angry: gl.getUniformLocation(program, "uAngry")
      };
      gl.enableVertexAttribArray(this.loc.pos);
      gl.enableVertexAttribArray(this.loc.norm);
      gl.enableVertexAttribArray(this.loc.uv);
      gl.uniform1i(this.loc.texture, 0);
      return program;
    }
    setCharacter(who) {
      if (who === this.who) return;
      this.model = buildModel(who);
      this.who = who;
      this._glMeshes = {};
      this._preloadTextures();
    }
    _worldMatrices() {
      return worldMatricesFor(this.model);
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
      const name = lifted || falling ? "dangle" : "base";
      const asset = getAsset(this.who, name);
      if (!asset) return { center: [0, 0], offset: [0, 0], scale: 1 };
      const positions = skinAsset(this, asset, worlds);
      return screenFrame(positions, worlds, vp, w, h, lifted, falling);
    }
    _glMesh(asset, key) {
      if (this._glMeshes[key]) return this._glMeshes[key];
      const gl = this.gl;
      const make = (data, type) => {
        const buffer = gl.createBuffer();
        gl.bindBuffer(type, buffer);
        gl.bufferData(type, data, gl.STATIC_DRAW);
        return buffer;
      };
      const mesh = {
        pos: make(new Float32Array(asset.header.vertices * 3), gl.ARRAY_BUFFER),
        norm: make(new Float32Array(asset.header.vertices * 3), gl.ARRAY_BUFFER),
        uv: make(asset.uvs, gl.ARRAY_BUFFER),
        front: make(asset.frontIndices, gl.ELEMENT_ARRAY_BUFFER),
        back: make(asset.backIndices, gl.ELEMENT_ARRAY_BUFFER),
        frontCount: asset.frontIndices.length,
        backCount: asset.backIndices.length
      };
      this._glMeshes[key] = mesh;
      return mesh;
    }
    isReady(state) {
      const name = skinNameForState(state);
      const asset = getAsset(this.who, name);
      if (!asset) return false;
      const front = this._texture(asset.header.front_texture);
      const back = this._texture(asset.header.back_texture);
      return !!(front && front.ready && back && back.ready);
    }
    _blinkTexture(asset, state) {
      if (asset.header.state !== "base" || !asset.header.blink_texture) return null;
      const s = state || {};
      const t = (s.time || 0) / 1000;
      const offset = this.who === "penny" ? 0.7 : (this.who === "nina" ? 0.3 : 1.8);
      const closed = s.sleeping || s.action === "sleep" ||
        (!s.reduced && blinkAmount(t, offset) < 0.985);
      if (!closed) return null;
      const entry = this._texture(asset.header.blink_texture);
      return entry && entry.ready ? entry : null;
    }
    _draw(asset, key, positions, normals, front, back) {
      const gl = this.gl;
      const mesh = this._glMesh(asset, key);
      gl.bindBuffer(gl.ARRAY_BUFFER, mesh.pos);
      gl.bufferData(gl.ARRAY_BUFFER, positions, gl.DYNAMIC_DRAW);
      gl.vertexAttribPointer(this.loc.pos, 3, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, mesh.norm);
      gl.bufferData(gl.ARRAY_BUFFER, normals, gl.DYNAMIC_DRAW);
      gl.vertexAttribPointer(this.loc.norm, 3, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, mesh.uv);
      gl.vertexAttribPointer(this.loc.uv, 2, gl.FLOAT, false, 0, 0);
      gl.uniform4fv(this.loc.uvRect, new Float32Array([0, 0, 1, 1]));
      gl.uniform1f(this.loc.fur, this.who === "penny" ? 0.35 : 1.0);
      gl.uniform1f(this.loc.tint, 0);
      gl.uniform1f(this.loc.texStrength, 1);
      gl.uniform1f(this.loc.angry, this._angry ? 1 : 0);
      for (const part of [
        { indices: mesh.front, count: mesh.frontCount, entry: front },
        { indices: mesh.back, count: mesh.backCount, entry: back }
      ]) {
        if (!part.count || !part.entry || !part.entry.ready) continue;
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, part.entry.texture);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, part.indices);
        gl.drawElements(gl.TRIANGLES, part.count, gl.UNSIGNED_SHORT, 0);
      }
    }
    render(state) {
      const gl = this.gl;
      if (gl.isContextLost && gl.isContextLost()) return false;
      const stateName = skinNameForState(state);
      const asset = getAsset(this.who, stateName);
      if (!asset) return false;
      const front = this._texture(asset.header.front_texture);
      const back = this._texture(asset.header.back_texture);
      if (!front || !front.ready || !back || !back.ready) return false;
      this._angry = !!state.angry;
      const blink = this._blinkTexture(asset, state);
      applyPose(this.model, state);
      const worlds = this._worldMatrices();
      const positions = skinAsset(this, asset, worlds);
      const dpr = Math.min(2, global.devicePixelRatio || 1);
      const w = Math.max(2, Math.round((this.canvas.clientWidth || 360) * dpr));
      const h = Math.max(2, Math.round((this.canvas.clientHeight || 400) * dpr));
      if (this.canvas.width !== w || this.canvas.height !== h) {
        this.canvas.width = w; this.canvas.height = h;
      }
      gl.viewport(0, 0, w, h);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.useProgram(this.program);
      const proj = mPerspective(32 * Math.PI / 180, w / h, 0.1, 30);
      const view = mLookAt(CAMERA_EYE, CAMERA_TARGET, [0, 1, 0]);
      const vp = mMultiply(proj, view);
      gl.uniformMatrix4fv(this.loc.vp, false, new Float32Array(vp));
      gl.uniform3fv(this.loc.eye, new Float32Array(CAMERA_EYE));
      const frame = screenFrame(positions, worlds, vp, w, h,
        !!state.lifting, !!state.falling);
      gl.uniform2fv(this.loc.center, new Float32Array(frame.center));
      gl.uniform2fv(this.loc.offset, new Float32Array(frame.offset));
      gl.uniform1f(this.loc.scale, frame.scale);
      this._draw(asset, `${this.who}_${stateName}`, positions,
                 this._normals, blink || front, back);
      return true;
    }
  }

  /* ---------------------------------------- renderer software texturizzato
     Se WebGL non c'è, la stessa mesh viene rasterizzata su canvas: non si
     torna mai a una tavola 2D né a un modello procedurale senza texture. */
  class SoftRenderer {
    constructor(canvas, who, options) {
      const ctx = canvas.getContext && canvas.getContext("2d", { alpha: true });
      if (!ctx) throw new Error("canvas 2D non disponibile");
      const opts = options || {};
      this.canvas = canvas;
      this.ctx = ctx;
      this.who = who || "nina";
      this.textureBases = textureBasesFor(opts);
      this.textureBase = this.textureBases[0] || "";
      this.textureCache = {};
      this.model = buildModel(this.who);
      this.kind = "canvas2d";
      this._preloadTextures();
    }
    _preloadTextures() {
      for (const state of ["base", "dangle", "angry"]) {
        const asset = getAsset(this.who, state);
        if (!asset) continue;
        this._texture(asset.header.front_texture);
        this._texture(asset.header.back_texture);
        if (asset.header.blink_texture) this._texture(asset.header.blink_texture);
      }
    }
    _surface(width, height) {
      if (global.OffscreenCanvas) return new global.OffscreenCanvas(width, height);
      const doc = this.canvas.ownerDocument || global.document;
      if (doc && doc.createElement) return doc.createElement("canvas");
      return null;
    }
    _texture(name) {
      if (!name || !this.textureBases.length || typeof global.Image !== "function") return null;
      if (this.textureCache[name]) return this.textureCache[name];
      const entry = { ready: false, failed: false, sourceIndex: 0,
                      image: new global.Image() };
      const loadSource = index => {
        entry.sourceIndex = index;
        entry.image.src = textureURL(this.textureBases[index], name);
      };
      entry.image.onload = () => {
        try {
          const img = entry.image;
          const surface = this._surface(img.naturalWidth || img.width,
                                         img.naturalHeight || img.height);
          if (!surface) { entry.failed = true; return; }
          surface.width = img.naturalWidth || img.width;
          surface.height = img.naturalHeight || img.height;
          const ctx = surface.getContext("2d");
          ctx.drawImage(img, 0, 0);
          entry.data = ctx.getImageData(0, 0, surface.width, surface.height).data;
          entry.width = surface.width;
          entry.height = surface.height;
          entry.ready = true;
          entry.failed = false;
        } catch (error) {
          entry.failed = true;
        }
      };
      entry.image.onerror = () => {
        if (entry.sourceIndex + 1 < this.textureBases.length) {
          loadSource(entry.sourceIndex + 1);
        } else {
          entry.failed = true;
        }
      };
      this.textureCache[name] = entry;
      loadSource(0);
      return entry;
    }
    setCharacter(who) {
      if (who === this.who) return;
      this.model = buildModel(who);
      this.who = who;
      this._preloadTextures();
    }
    _worldMatrices() {
      return worldMatricesFor(this.model);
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
    isReady(state) {
      const name = skinNameForState(state);
      const asset = getAsset(this.who, name);
      if (!asset) return false;
      const front = this._texture(asset.header.front_texture);
      const back = this._texture(asset.header.back_texture);
      return !!(front && front.ready && back && back.ready);
    }
    _screenFrame(worlds, vp, w, h, lifted, falling, asset, state) {
      const use = asset || getAsset(this.who, skinNameForState(state));
      if (!use) return { center: [0, 0], offset: [0, 0], scale: 1 };
      const positions = skinAsset(this, use, worlds);
      return screenFrame(positions, worlds, vp, w, h, lifted, falling);
    }
    _raster(image, positions, normals, uvs, faces, texture, frame, vp, w, h,
            zbuffer, eye) {
      const data = image.data;
      const tw = texture.width, th = texture.height, tex = texture.data;
      const focal = (h * 0.5) / Math.tan(32 * Math.PI / 180 / 2);
      for (let i = 0; i < faces.length; i += 3) {
        const ia = faces[i] * 3, ib = faces[i + 1] * 3, ic = faces[i + 2] * 3;
        const project = p => {
          const x = p[0], y = p[1], z = p[2];
          const cx = vp[0] * x + vp[4] * y + vp[8] * z + vp[12];
          const cy = vp[1] * x + vp[5] * y + vp[9] * z + vp[13];
          const cw = vp[3] * x + vp[7] * y + vp[11] * z + vp[15];
          const d = Math.max(0.02, cw);
          const nx = (cx / d - frame.center[0]) * frame.scale + frame.offset[0];
          const ny = (cy / d - frame.center[1]) * frame.scale + frame.offset[1];
          return [(nx * 0.5 + 0.5) * w, (0.5 - ny * 0.5) * h, cw];
        };
        const a = project([positions[ia], positions[ia + 1], positions[ia + 2]]);
        const b = project([positions[ib], positions[ib + 1], positions[ib + 2]]);
        const c = project([positions[ic], positions[ic + 1], positions[ic + 2]]);
        const area = (b[0] - a[0]) * (c[1] - a[1]) -
                     (b[1] - a[1]) * (c[0] - a[0]);
        if (area >= 0) continue;
        const x0 = Math.max(0, Math.floor(Math.min(a[0], b[0], c[0])));
        const x1 = Math.min(w - 1, Math.ceil(Math.max(a[0], b[0], c[0])));
        const y0 = Math.max(0, Math.floor(Math.min(a[1], b[1], c[1])));
        const y1 = Math.min(h - 1, Math.ceil(Math.max(a[1], b[1], c[1])));
        if (x0 > x1 || y0 > y1) continue;
        const den = (b[0] - a[0]) * (c[1] - a[1]) -
                    (c[0] - a[0]) * (b[1] - a[1]);
        if (Math.abs(den) < 1e-8) continue;
        for (let y = y0; y <= y1; y++) {
          for (let x = x0; x <= x1; x++) {
            const wa = ((b[0] - x) * (c[1] - y) -
                        (c[0] - x) * (b[1] - y)) / den;
            const wb = ((c[0] - x) * (a[1] - y) -
                        (a[0] - x) * (c[1] - y)) / den;
            const wc = 1 - wa - wb;
            if (wa < 0 || wb < 0 || wc < 0) continue;
            const z = wa * a[2] + wb * b[2] + wc * c[2];
            const zi = y * w + x;
            if (z <= zbuffer[zi]) continue;
            const u = wa * uvs[ia / 3 * 2] + wb * uvs[ib / 3 * 2] +
                      wc * uvs[ic / 3 * 2];
            const v = wa * uvs[ia / 3 * 2 + 1] + wb * uvs[ib / 3 * 2 + 1] +
                      wc * uvs[ic / 3 * 2 + 1];
            const tx = Math.max(0, Math.min(tw - 1, Math.floor(u * (tw - 1))));
            const ty = Math.max(0, Math.min(th - 1,
                                Math.floor((1 - v) * (th - 1))));
            const ti = (ty * tw + tx) * 4;
            if (tex[ti + 3] < 115) continue;
            const nx = wa * normals[ia] + wb * normals[ib] + wc * normals[ic];
            const ny = wa * normals[ia + 1] + wb * normals[ib + 1] +
                       wc * normals[ic + 1];
            const nz = wa * normals[ia + 2] + wb * normals[ib + 2] +
                       wc * normals[ic + 2];
            const nl = Math.hypot(nx, ny, nz) || 1;
            const diffuse = Math.max(0, (nx * 0.35 + ny * 0.78 + nz * 0.52) / nl);
            const shade = 0.70 + 0.30 * diffuse;
            zbuffer[zi] = z;
            const di = zi * 4;
            data[di] = Math.min(255, tex[ti] * shade);
            data[di + 1] = Math.min(255, tex[ti + 1] * shade);
            data[di + 2] = Math.min(255, tex[ti + 2] * shade);
            data[di + 3] = 255;
          }
        }
      }
    }
    render(state) {
      const stateName = skinNameForState(state);
      const asset = getAsset(this.who, stateName);
      if (!asset) return false;
      const front = this._texture(asset.header.front_texture);
      const back = this._texture(asset.header.back_texture);
      if (!front || !front.ready || !back || !back.ready) return false;
      applyPose(this.model, state);
      const worlds = this._worldMatrices();
      const positions = skinAsset(this, asset, worlds);
      const dpr = Math.min(1.5, global.devicePixelRatio || 1);
      const w = Math.max(2, Math.round((this.canvas.clientWidth || 360) * dpr));
      const h = Math.max(2, Math.round((this.canvas.clientHeight || 400) * dpr));
      if (this.canvas.width !== w || this.canvas.height !== h) {
        this.canvas.width = w; this.canvas.height = h;
      }
      const proj = mPerspective(32 * Math.PI / 180, w / h, 0.1, 30);
      const view = mLookAt(CAMERA_EYE, CAMERA_TARGET, [0, 1, 0]);
      const vp = mMultiply(proj, view);
      const frame = screenFrame(positions, worlds, vp, w, h,
        !!state.lifting, !!state.falling);
      const image = this.ctx.createImageData ? this.ctx.createImageData(w, h) :
        { data: new Uint8ClampedArray(w * h * 4), width: w, height: h };
      const zbuffer = new Float32Array(w * h);
      zbuffer.fill(-1e9);
      this._raster(image, positions, this._normals, asset.uvs,
        asset.frontIndices, front, frame, vp, w, h, zbuffer, CAMERA_EYE);
      this._raster(image, positions, this._normals, asset.uvs,
        asset.backIndices, back, frame, vp, w, h, zbuffer, CAMERA_EYE);
      if (this.ctx.putImageData) this.ctx.putImageData(image, 0, 0);
      if (state.angry && this.ctx.save && this.ctx.fillRect) {
        this.ctx.save();
        this.ctx.globalCompositeOperation = "source-atop";
        this.ctx.fillStyle = "rgba(255,70,45,0.24)";
        this.ctx.fillRect(0, 0, w, h);
        this.ctx.restore();
      }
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


  global.PennyRig3D = {
    version: 2,
    buildModel,
    applyPose,
    modelBottom(model) {
      const worlds = worldMatricesFor(model);
      let bottom = Infinity;
      for (const b of Object.values(model.bones)) {
        if (!b.mesh) continue;
        const mm = mMultiply(mMultiply(worlds[b.name],
          mTranslate(b.moff[0], b.moff[1], b.moff[2])),
          mScale(b.ms[0], b.ms[1], b.ms[2]));
        const pts = b.mesh.shape === "cone" ? [[0, .5, 0], [0, -.5, 0]] :
                    b.mesh.shape === "cylinder" ? [[0, -.5, 0], [0, .5, 0]] :
                    [[0, -1, 0], [0, 1, 0]];
        for (const p of pts) {
          const q = [
            mm[0] * p[0] + mm[4] * p[1] + mm[8] * p[2] + mm[12],
            mm[1] * p[0] + mm[5] * p[1] + mm[9] * p[2] + mm[13],
            mm[2] * p[0] + mm[6] * p[1] + mm[10] * p[2] + mm[14]
          ];
          bottom = Math.min(bottom, q[1]);
        }
      }
      return bottom;
    },
    create,
    SoftRenderer,
    parseP3D,
    getAsset,
    matrices: { mIdentity, mMultiply, mCompose, mPerspective, mLookAt },
    shapes: { sphere: makeSphere, cylinder: makeCylinder }
  };
})(typeof window !== "undefined" ? window : globalThis);
