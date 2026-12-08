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
  function mOrthographic(fovy, aspect, near, far, distance) {
    // Le tavole originali sono disegni ortografici: mantenerne la stessa
    // proiezione evita che fronte, guance e zampe cambino proporzione appena
    // il pet si muove. Il volume resta vero 3D: parallasse, normali, luci e
    // superfici laterali continuano a essere calcolati nello spazio.
    const halfH = Math.max(0.1, distance * Math.tan(fovy / 2));
    const halfW = halfH * aspect;
    const nf = 1 / (near - far);
    return [1 / halfW, 0, 0, 0, 0, 1 / halfH, 0, 0,
      0, 0, 2 * nf, 0, 0, 0, (far + near) * nf, 1];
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
    const body = cat ? [0.14, 0.16, 0.20] : [0.66, 0.44, 0.22];
    const dark = cat ? [0.08, 0.09, 0.12] : [0.36, 0.20, 0.10];
    const light = cat ? [0.78, 0.80, 0.77] : [0.94, 0.85, 0.68];
    const nose = cat ? [0.20, 0.085, 0.095] : [0.055, 0.035, 0.032];
    const iris = cat ? [0.30, 0.58, 0.32] : [0.25, 0.15, 0.07];
    const root = makeBone("root", null, [0, 0, 0], [0, 0, 0], null, bones);
    const hips = makeBone("hips", root, [0, 0.95, 0], [0, 0, 0],
      M("sphere", cat ? [0.46, 0.58, 0.37] : [0.52, 0.60, 0.42], body,
        null, RT(who, "body", FUR_BODY, 1)), bones);
    const spine = makeBone("spine", hips, [0, 0.32, 0], [0, 0, 0], null, bones);
    const chest = makeBone("chest", spine, [0, 0.32, 0], [0, 0, 0],
      M("sphere", cat ? [0.44, 0.46, 0.35] : [0.50, 0.48, 0.41], body,
        null, RT(who, "body", [0.20, 0.10, 0.84, 0.78], 1)), bones);
    const neck = makeBone("neck", chest, [0, 0.30, 0], [0, 0, 0], null, bones);
    const scruff = makeBone("scruff", neck, [0, 0.17, 0], [0, 0, 0], null, bones);
    const head = makeBone("head", scruff, [0, 0.14, 0], [0, 0, 0],
      M("sphere", cat ? [0.55, 0.50, 0.48] : [0.58, 0.53, 0.50], body,
        null, RT(who, "head", FUR_HEAD, 1)), bones);
    makeBone("muzzle", head, [cat ? 0.52 : 0.53, cat ? -0.25 : -0.20, cat ? 0.10 : 0], [0, 0, 0],
      M("sphere", cat ? [0.30, 0.20, 0.27] : [0.34, 0.22, 0.30], light,
        null, RT(who, "head", FUR_MUZZLE, 1)), bones);
    makeBone("nose", head, [cat ? 0.88 : 0.90, cat ? -0.16 : -0.17, cat ? 0.10 : 0], [0, 0, 0],
      M("sphere", cat ? [0.09, 0.07, 0.10] : [0.10, 0.075, 0.11], nose), bones);
    makeBone("mouth", head, [cat ? 0.82 : 0.84, cat ? -0.42 : -0.40, cat ? 0.10 : 0], [0, 0, 0],
      M("sphere", [0.09, 0.028, 0.09], dark), bones);

    for (const side of [-1, 1]) {
      const tag = side < 0 ? "l" : "r";
      makeBone("ear_" + tag, head,
        cat ? [-0.08, 0.52, side * 0.34] : [-0.06, -0.04, side * 0.51],
        [0, 0, side * (cat ? 0.12 : 0.40)],
        M("sphere", cat ? [0.25, 0.32, 0.18] : [0.25, 0.46, 0.18],
          dark, null, RT(who, "ear", FUR_EAR, 1)), bones);
      const eye = makeBone("eye_" + tag, head,
        [cat ? 0.57 : 0.60, cat ? -0.03 : 0.12, side < 0 ? (cat ? -0.242 : -0.359) : (cat ? 0.494 : 0.332)], [0, 0, 0],
        M("sphere", [0.100, 0.130, 0.078], iris), bones);
      makeBone("pupil_" + tag, eye, [0.062, 0, 0], [0, 0, 0],
        M("sphere", [0.043, 0.070, 0.035], [0.012, 0.016, 0.019]), bones);
      makeBone("glint_" + tag, eye, [0.086, 0.042, side * 0.009], [0, 0, 0],
        M("sphere", [0.016, 0.017, 0.016], [0.97, 0.99, 1.0]), bones);

      makeBone("front_" + tag, chest,
        [0, 0, side * (cat ? 0.40 : 0.43)], [0, 0, 0],
        M("sphere", [0.14, 0.24, 0.14], body, null,
          RT(who, "leg_fu", FUR_LEG_U, 1)), bones);
      makeBone("fore_" + tag, bones["front_" + tag], [0, -0.38, 0], [0, 0, 0],
        M("sphere", [0.12, 0.22, 0.12], body, null,
          RT(who, "leg_fl", FUR_LEG_L, 1)), bones);
      makeBone("front_" + tag + "_paw", bones["fore_" + tag], [0.04, -0.32, 0],
        [0, 0, 0], M("sphere", [0.17, 0.14, 0.17], light, null,
          RT(who, "leg_fl", FUR_PAW, 1)), bones);

      makeBone("hind_" + tag, hips,
        [0, -0.22, side * (cat ? 0.25 : 0.28)], [0, 0, 0],
        M("sphere", [0.20, 0.25, 0.18], body, null,
          RT(who, "leg_fu", FUR_LEG_U, 1)), bones);
      makeBone("shin_" + tag, bones["hind_" + tag], [0, -0.38, 0], [0, 0, 0],
        M("sphere", [0.14, 0.22, 0.14], body, null,
          RT(who, "leg_fl", FUR_LEG_L, 1)), bones);
      makeBone("hind_" + tag + "_paw", bones["shin_" + tag], [0.10, -0.22, 0],
        [0, 0, 0], M("sphere", [0.24, 0.12, 0.19], light, null,
          RT(who, "leg_hl", FUR_PAW, 1)), bones);
    }
    makeBone("tail_0", hips, [-0.25, 0.15, -0.08], [0, 0, 0],
      M("sphere", [0.20, 0.14, 0.14], body, null, RT(who, "tail_base", FUR_TAIL, 1)), bones);
    makeBone("tail_1", bones.tail_0, [-0.25, 0.16, -0.12], [0, 0, 0],
      M("sphere", [0.18, 0.12, 0.12], body, null, RT(who, "tail_base", FUR_TAIL, 1)), bones);
    makeBone("tail_2", bones.tail_1, [-0.20, 0.18, -0.14], [0, 0, 0],
      M("sphere", [0.16, 0.10, 0.10], body, null, RT(who, "tail_base", FUR_TAIL, 1)), bones);
    if (cat) {
      makeBone("tail_3", bones.tail_2, [-0.14, 0.18, -0.10], [0, 0, 0],
        M("sphere", [0.13, 0.085, 0.085], light, null, RT(who, "tail_tip", FUR_TAIL, 1)), bones);
    }
    return { who, root, bones, kind: "plush_biped" };
  }

  function buildPenny() {
    const bones = {};
    const blue = [0.12, 0.29, 0.48];
    const pale = [0.90, 0.85, 0.69];
    const coral = [0.91, 0.49, 0.18];
    const gold = [0.95, 0.73, 0.25];
    const ink = [0.025, 0.030, 0.035];
    const root = makeBone("root", null, [0, 0, 0], [0, 0, 0], null, bones);
    const body = makeBone("body", root, [0, 1.25, 0], [0, 0, 0],
      M("cylinder", [0.30, 0.95, 0.27], blue, null,
        PT([0.26, 0.22, 0.74, 0.76], 0)), bones);
    makeBone("band", body, [0, 0.86, 0], [0, 0, 0],
      M("cylinder", [0.33, 0.07, 0.30], gold, null,
        PT([0.25, 0.12, 0.75, 0.28], 0)), bones);
    makeBone("cap", body, [0, 0.98, 0], [0, 0, 0],
      M("sphere", [0.33, 0.16, 0.30], blue, null,
        PT([0.24, 0.04, 0.76, 0.22], 0)), bones);
    makeBone("tip", body, [0, -1.03, 0], [0, 0, 0],
      M("cone", [0.23, 0.42, 0.22], coral, [0, -0.01, 0],
        PT([0.24, 0.80, 0.76, 0.98], 0)), bones);
    makeBone("star", body, [-0.25, 1.26, -0.16], [0, 0, 0],
      M("sphere", [0.11, 0.11, 0.06], gold), bones);
    makeBone("head", body, [0, 0.65, 0], [0, 0, 0], null, bones);
    for (const side of [-1, 1]) {
      const tag = side < 0 ? "l" : "r";
      const eye = makeBone("eye_" + tag, bones.head,
        [0.25, 0.0, side < 0 ? -0.082 : 0.093], [0, 0, 0],
        M("sphere", [0.060, 0.085, 0.052], [0.025, 0.030, 0.035]), bones);
      makeBone("pupil_" + tag, eye, [0.062, 0, 0], [0, 0, 0],
        M("sphere", [0.028, 0.040, 0.023], ink), bones);
      makeBone("glint_" + tag, eye, [0.084, 0.034, -side * 0.007], [0, 0, 0],
        M("sphere", [0.013, 0.015, 0.013], [1, 0.98, 0.90]), bones);
      const arm = makeBone("arm_" + tag, body, [0, 0.24, side * 0.28],
        [side * 0.18, 0, side * 0.18],
        M("sphere", [0.09, 0.24, 0.09], blue, [0, -0.20, 0],
          PT([0.20, 0.30, 0.80, 0.66], 0)), bones);
      makeBone("hand_" + tag, arm, [0.04, -0.47, side * 0.04], [0, 0, 0],
        M("sphere", [0.11, 0.11, 0.11], coral, null,
          PT([0.18, 0.05, 0.82, 0.25], 0)), bones);
    }
    makeBone("mouth", bones.head, [0.30, -0.10, 0], [0, 0, 0],
      M("sphere", [0.070, 0.026, 0.085], ink), bones);
    return { who: "penny", root, bones, kind: "plush_pen" };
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
    model.pre = mIdentity();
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
        eye.bs = [1, v, 1];
        const pupil = B(model, "pupil_" + side);
        if (pupil) pupil.bs = [1, v, 1];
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

    if (String(model.kind).endsWith("pen")) {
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
        root.r[2] = -Math.PI / 2;
        rot(model, "body", 0, 0, 0.34);
        rot(model, "head", 0, 0, -0.30);
        rot(model, "arm_l", 0.5, 0, -0.10);
        rot(model, "arm_r", 0.5, 0, 0.10);
        doBlink(model, 0, 4.49);
      } else if (action === "laugh") {
        root.p[1] = Math.abs(Math.sin(tt * 6.5)) * 0.10;
        rot(model, "arm_l", -0.9, 0, -0.85);
        rot(model, "arm_r", -0.9, 0, 0.85);
        rot(model, "head", -0.12, 0, Math.sin(tt * 6.5) * 0.08);
      } else if (action === "belly") {
        root.p = [0, 0.16, 0];
        root.r = [0, baseYaw, Math.PI / 2];
        rot(model, "arm_l", -0.35, 0, -0.45);
        rot(model, "arm_r", -0.35, 0, 0.45);
        rot(model, "head", 0, 0, -0.20);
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
      } else if (s.sad) {
        root.p[1] = -0.08;
        rot(model, "body", 0, 0, 0.16);
        rot(model, "head", 0, gaze * 0.10, -0.34);
        rot(model, "arm_l", 0.20, 0, -0.12);
        rot(model, "arm_r", 0.20, 0, 0.12);
        rot(model, "star", 0, 0, -0.35);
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

    // Nina e Buddy: peluche bipedi in riposo, quadrupedi nella camminata.
    // La stessa mesh e lo stesso scheletro generano tutte le pose.
    if (s.bind) {
      root.r = [0, baseYaw, 0];
      model.lastPose = { rootY: 0, yaw: baseYaw, action: "bind", lift: false };
      return model;
    }
    const cat = who === "nina";
    const tt = reduced ? 0 : t;
    const legNames = ["front_l", "front_r", "hind_l", "hind_r"];
    const lowerNames = {
      front_l: "fore_l", front_r: "fore_r", hind_l: "shin_l", hind_r: "shin_r"
    };
    const pawNames = {
      front_l: "front_l_paw", front_r: "front_r_paw",
      hind_l: "hind_l_paw", hind_r: "hind_r_paw"
    };
    root.p = [0, Math.sin(tt * (cat ? 1.7 : 2.0)) * 0.012, 0];
    root.r = [0, baseYaw, 0];
    rot(model, "head", 0, gaze * 0.22,
        gaze * 0.035 + Math.sin(tt * (cat ? 0.83 : 1.1)) * 0.018);
    rot(model, "ear_l", 0, 0, cat ? 0.08 : 0.30);
    rot(model, "ear_r", 0, 0, cat ? -0.08 : -0.30);
    rot(model, "spine", 0, 0, Math.sin(tt * 1.7) * 0.018);
    rot(model, "chest", 0, 0, Math.sin(tt * 1.7 + 0.7) * 0.015);
    for (const name of legNames) {
      const side = name.endsWith("_l") ? -1 : 1;
      rot(model, name, -side * 0.08, 0, side * 0.04);
      rot(model, lowerNames[name], 0, 0, 0);
      rot(model, pawNames[name], 0, 0, 0);
    }
    for (let i = 0; i < 4; i++) {
      if (!B(model, "tail_" + i)) continue;
      const sway = Math.sin(tt * (cat ? 1.55 : 4.2) + i * 0.62);
      rot(model, "tail_" + i, 0, sway * (cat ? 0.10 : 0.20),
          sway * (cat ? 0.05 : 0.08));
    }

    if (moving) {
      const phase = tt * (cat ? 8.2 : 9.4);
      const gait = clamp(speed / 85, 0.25, 1);
      const bob = Math.abs(Math.sin(phase)) * (cat ? 0.035 : 0.055);
      root.p = [0, 1.02 + bob, 0];
      root.r = [0, baseYaw, -1.32];
      rot(model, "head", 0, gaze * 0.14, -1.27 + Math.sin(phase) * 0.025);
      rot(model, "spine", 0, 0, Math.sin(phase) * 0.035);
      rot(model, "chest", 0, 0, Math.sin(phase + 0.7) * 0.035);
      const offsets = [0, Math.PI, Math.PI * 0.5, Math.PI * 1.5];
      legNames.forEach((name, i) => {
        const side = name.endsWith("_l") ? -1 : 1;
        const wave = Math.sin(phase + offsets[i]);
        const swing = wave * (cat ? 0.42 : 0.50) * gait;
        rot(model, name, -side * 0.05, 0, 1.43 + swing);
        rot(model, lowerNames[name], 0, 0, -Math.max(0, -wave) * 0.58 * gait);
        rot(model, pawNames[name], 0, 0, -swing * 0.45);
      });
      for (let i = 0; i < 4; i++) {
        if (!B(model, "tail_" + i)) continue;
        const sway = Math.sin(tt * (cat ? 1.8 : 4.5) + i * 0.6);
        rot(model, "tail_" + i, 0, sway * 0.10, -0.85 + sway * 0.10 - i * 0.04);
      }
      if (!cat) {
        addRot(model, "ear_l", Math.sin(phase) * 0.10 * gait, 0, 0);
        addRot(model, "ear_r", -Math.sin(phase) * 0.10 * gait, 0, 0);
      }
    } else if (lift) {
      const pose = s.lift_pose || (s.falling ? "fall" : "dangle");
      const isFall = ["fall", "fall_left", "fall_right"].includes(pose);
      const held = ["held", "held_left", "held_right"].includes(pose);
      const grab = pose === "grab";
      const isLift = ["lift", "lift_left", "lift_right"].includes(pose);
      const isRise = ["rise", "rise_left", "rise_right"].includes(pose);
      const side = /_left$/.test(pose) ? -1 : (/_right$/.test(pose) ? 1 : 0);
      const progress = clamp(s.lift_progress === undefined ? 1 : s.lift_progress, 0, 1);
      const sway = Math.sin(tt * (held ? 4.2 : 1.7));
      root.p = [0, 0.07 + (held ? Math.abs(Math.sin(tt * 5.2)) * 0.025 : 0), 0];
      root.r = [0, baseYaw + sway * 0.045 + side * 0.13,
        (held ? 0.16 : (isFall ? -0.10 : 0.06)) + side * 0.08];
      rot(model, "spine", 0, 0, held ? -0.08 : 0.04);
      rot(model, "head", 0, gaze * 0.16, isFall ? -0.38 : (held ? -0.30 : -0.46));
      rot(model, "ear_l", 0, 0, cat ? -0.34 : -0.62);
      rot(model, "ear_r", 0, 0, cat ? 0.34 : 0.62);
      if (isFall) {
        rot(model, "front_l", 0.20, 0, -2.35);
        rot(model, "front_r", -0.20, 0, 2.35);
        rot(model, "fore_l", 0, 0, -0.30);
        rot(model, "fore_r", 0, 0, 0.30);
        rot(model, "hind_l", 0, 0, -0.42);
        rot(model, "hind_r", 0, 0, 0.42);
      } else if (held) {
        rot(model, "front_l", 0, 0, -0.70 - side * 0.10);
        rot(model, "front_r", 0, 0, 0.70 - side * 0.10);
        rot(model, "fore_l", 0, 0, -0.85);
        rot(model, "fore_r", 0, 0, 0.85);
        rot(model, "hind_l", 0, 0, -0.35 + sway * 0.05);
        rot(model, "hind_r", 0, 0, 0.35 - sway * 0.05);
        rot(model, "shin_l", 0, 0, -0.45);
        rot(model, "shin_r", 0, 0, 0.45);
      } else {
        const reach = grab ? 0.18 : (isLift ? 0.30 : (isRise ? 0.42 : 0.24));
        rot(model, "front_l", 0, 0, -0.30 - reach + sway * 0.04);
        rot(model, "front_r", 0, 0, 0.30 + reach - sway * 0.04);
        rot(model, "fore_l", 0, 0, -0.18);
        rot(model, "fore_r", 0, 0, 0.18);
        rot(model, "hind_l", 0, 0, -0.20 + sway * 0.05 + side * 0.06);
        rot(model, "hind_r", 0, 0, 0.20 - sway * 0.05 + side * 0.06);
        rot(model, "shin_l", 0, 0, 0.18);
        rot(model, "shin_r", 0, 0, -0.18);
        if (isRise) root.r[2] -= 0.18 * progress;
      }
      for (let i = 0; i < 4; i++) {
        if (B(model, "tail_" + i))
          addRot(model, "tail_" + i, 0, sway * 0.08, -0.10 - i * 0.03);
      }
    } else if (action === "sleep" || s.sleeping) {
      root.p = [0, 0.47, 0];
      root.r = [0, baseYaw, -1.34];
      rot(model, "head", 0, 0, -1.25);
      rot(model, "spine", 0, 0, 0.08);
      legNames.forEach((name, i) => {
        rot(model, name, 0, 0, 1.36 + (i < 2 ? 0.16 : -0.10));
        rot(model, lowerNames[name], 0, 0, -0.95);
        rot(model, pawNames[name], 0, 0, 0.35);
      });
      for (let i = 0; i < 4; i++) {
        if (B(model, "tail_" + i)) rot(model, "tail_" + i, 0, 0, -0.55 - i * 0.12);
      }
      doBlink(model, 0, 4.49);
    } else if (action === "laugh") {
      root.p = [0, Math.abs(Math.sin(tt * 6.5)) * 0.10, 0];
      rot(model, "front_l", 0, 0, -0.75);
      rot(model, "front_r", 0, 0, 0.75);
      rot(model, "head", -0.10, 0, Math.sin(tt * 6.5) * 0.10);
    } else if (action === "belly") {
      root.p = [0, 0.16, 0];
      root.r = [0, baseYaw, Math.PI / 2];
      rot(model, "head", 0, 0, -0.20);
      legNames.forEach(name => {
        rot(model, name, 0, 0, 0.55);
        rot(model, lowerNames[name], 0, 0, -0.90);
        rot(model, pawNames[name], 0, 0, 0.35);
      });
    } else if (action === "dance") {
      root.r = [0, baseYaw + Math.sin(tt * 2.8) * 0.42, Math.sin(tt * 5.0) * 0.09];
      root.p = [0, Math.abs(Math.sin(tt * 5.0)) * 0.22, 0];
      rot(model, "front_l", 0, 0, -2.35 + Math.sin(tt * 5.0) * 0.30);
      rot(model, "front_r", 0, 0, 2.35 - Math.sin(tt * 5.0) * 0.30);
      rot(model, "fore_l", 0, 0, -0.35);
      rot(model, "fore_r", 0, 0, 0.35);
      rot(model, "head", 0, 0, Math.sin(tt * 5.0) * 0.14);
    } else if (action === "jump" || action === "rear") {
      root.p = [0, 0.18 + Math.abs(Math.sin(tt * 4.0)) * 0.20, 0];
      root.r = [0, baseYaw, -0.10];
      rot(model, "front_l", 0, 0, -2.30);
      rot(model, "front_r", 0, 0, 2.30);
      rot(model, "fore_l", 0, 0, -0.45);
      rot(model, "fore_r", 0, 0, 0.45);
      rot(model, "head", 0, gaze * 0.20, -0.14);
    } else if (action === "groom") {
      const wash = Math.sin(tt * 5.4);
      const left = wash >= 0;
      root.p = [0, -0.08, 0];
      rot(model, "head", 0.12, left ? 0.28 : -0.28, -0.55);
      rot(model, "front_l", 0, 0, left ? -2.05 + wash * 0.12 : -0.15);
      rot(model, "fore_l", 0, 0, left ? -0.70 : 0);
      rot(model, "front_r", 0, 0, left ? 0.15 : 2.05 + wash * 0.12);
      rot(model, "fore_r", 0, 0, left ? 0 : 0.70);
      rot(model, "hind_l", 0, 0, -0.18);
      rot(model, "hind_r", 0, 0, 0.18);
    } else if (action === "play") {
      const pounce = Math.abs(Math.sin(tt * 5.8));
      root.p = [0, pounce * 0.20, 0];
      root.r = [0, baseYaw, -0.18 + pounce * 0.14];
      rot(model, "front_l", 0, 0, -0.85 - pounce * 0.30);
      rot(model, "front_r", 0, 0, 0.85 + pounce * 0.30);
      rot(model, "fore_l", 0, 0, -0.65);
      rot(model, "fore_r", 0, 0, 0.65);
      rot(model, "head", 0, gaze * 0.20, 0.12);
    } else if (action === "think") {
      rot(model, "head", 0.10, gaze * 0.28, 0.20);
      addRot(model, "ear_l", 0, 0, cat ? 0.12 : 0.06);
      rot(model, "front_l", 0, 0, -0.60);
      root.p[1] = -0.04;
    } else if (s.sad) {
      root.p[1] = -0.09;
      rot(model, "spine", 0, 0, 0.10);
      rot(model, "head", 0, gaze * 0.10, -0.48);
      rot(model, "ear_l", 0, 0, cat ? -0.30 : -0.55);
      rot(model, "ear_r", 0, 0, cat ? 0.30 : 0.55);
      rot(model, "front_l", 0, 0, -0.12);
      rot(model, "front_r", 0, 0, 0.12);
      for (let i = 0; i < 4; i++) {
        if (B(model, "tail_" + i)) addRot(model, "tail_" + i, 0, 0, -0.18 - i * 0.04);
      }
    } else if (s.happy || s.reacting) {
      root.p[1] += Math.abs(Math.sin(tt * 6.0)) * 0.10;
      rot(model, "front_l", 0, 0, -0.75);
      rot(model, "front_r", 0, 0, 0.75);
      rot(model, "head", 0, gaze * 0.18, 0.08);
    }
    if (s.angry) {
      root.p[1] -= 0.04;
      rot(model, "head", 0, 0, -0.26);
      rot(model, "ear_l", 0, 0, cat ? -0.46 : -0.60);
      rot(model, "ear_r", 0, 0, cat ? 0.46 : 0.60);
      rot(model, "front_l", 0, 0, -1.25);
      rot(model, "front_r", 0, 0, 1.25);
      addRot(model, "spine", 0, 0, Math.sin(tt * 16) * 0.05);
      for (let i = 0; i < 4; i++) {
        if (B(model, "tail_" + i))
          addRot(model, "tail_" + i, 0, Math.sin(tt * 16 + i) * 0.28, 0);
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
  // Il bundle può arrivare dopo il primo disegno (caricamento lazy per
  // personaggio): ASSET_DATA è quindi una vista dinamica, non uno snapshot.
  const ASSET_DATA = global.PENNY_RIG3D_ASSET_DATA || {};
  const ASSET_CACHE = {};
  function assetData() {
    return global.PENNY_RIG3D_ASSET_DATA || ASSET_DATA;
  }
  const CAMERA_EYE = [6.4, 2.50, 0.0];
  const CAMERA_TARGET = [0.12, 1.25, 0];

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

  const WALK_CYCLE = ["walk1", "walk2", "walk3", "walk2"];
  const STATIC_STATE_MESHES = new Set([
    "angry", "blink", "happy", "sad", "thinking", "sleep", "walk1", "walk2", "walk3",
    "groom", "rear", "play", "doodle", "laugh", "dance", "belly"
  ]);

  function hasStateAsset(who, name) {
    return !!assetData()[`${who}_${name}`];
  }

  function availableState(who, name) {
    return hasStateAsset(who, name) ? name : "base";
  }

  function skinNameForState(state, who) {
    const s = state || {};
    const pet = who || s.who || "";
    if (s.lifting || s.falling) return "dangle";
    if (s.angry) return "angry";
    const action = s.action || "idle";
    if (s.sleeping || action === "sleep") return availableState(pet, "sleep");
    if (action === "think" || action === "thinking") {
      return availableState(pet, "thinking");
    }
    if (action === "jump" || action === "rear") {
      // La posa ``rear`` è la tavola originale impennata/di schiena.
      // Durante una normale svolta, invece, si continua a usare la mesh
      // della camminata o del riposo: è il modello 3D che ruota davvero.
      // Forzare ``rear`` per tutto il turning mostrava la schiena prima
      // ancora che il corpo fosse ruotato e faceva scattare la texture.
      return availableState(pet, "rear");
    }
    if (action === "groom") return availableState(pet, "groom");
    if (action === "play") {
      return availableState(pet, pet === "penny" ? "doodle" : "play");
    }
    if (action === "dance") return availableState(pet, "dance");
    if (action === "laugh") return availableState(pet, "laugh");
    if (action === "belly") return availableState(pet, "belly");
    if (s.happy || s.reacting || action === "happy") {
      return availableState(pet, "happy");
    }
    if (s.sad || action === "sad") return availableState(pet, "sad");
    // Il blink 3D è una mesh con le palpebre chiuse: non dipende più da
    // una texture 2D e non sovrascrive pose emotive o azioni.
    const blinkOffset = pet === "penny" ? 0.7 : (pet === "nina" ? 0.3 : 1.8);
    const blinkPhase = ((s.time || 0) / 1000 + blinkOffset) % 4.7;
    if (!s.reduced && !s.moving && action === "idle" &&
        !s.happy && !s.reacting && !s.sad &&
        (s.blink || (blinkPhase > 4.38 && blinkPhase < 4.60))) {
      return availableState(pet, "blink");
    }
    if (s.moving || action === "walk" || action === "run" ||
        action === "follow" || action === "zoom") {
      const raw = s.walk_frame === undefined
        ? Math.floor((s.time || 0) / 180) : Math.floor(Number(s.walk_frame) || 0);
      return availableState(pet, WALK_CYCLE[raw % WALK_CYCLE.length]);
    }
    return "base";
  }

  function stateNamesFor(who) {
    const prefix = `${who}_`;
    return Object.keys(assetData()).filter(key => key.startsWith(prefix));
  }

  function applyAssetPose(model, state, stateName, asset) {
    applyPose(model, state);
    if (!STATIC_STATE_MESHES.has(stateName) &&
        !(asset && asset.header && asset.header.static_pose)) return;
    // La mesh contiene già la postura della tavola originale. Conserviamo
    // soltanto il moto globale del pet: inclinazioni e imbardate della
    // postura non devono essere applicate una seconda volta. In particolare
    // la camminata ha una rotazione Z di circa -1.32 rad nello scheletro;
    // se resta nel nodo radice, ogni cambio di yaw la ricompone su un asse
    // obliquo e la silhouette si torce (il difetto più evidente durante
    // ``turning -> rear``).
    const p = model.root.p.slice();
    // Alcune pose statiche (soprattutto la camminata) azzerano root.r[1]
    // perché la tavola è già orientata.  Lo yaw del pet però continua a
    // cambiare durante ``turning``: va quindi letto dallo stato e applicato
    // all'intero volume, non recuperato da una posa che l'ha scartato.
    const stateYaw = Number(state && state.yaw);
    const yaw = Number.isFinite(stateYaw) ? stateYaw : model.root.r[1];
    const reference = Object.assign({}, asset.header.reference || {});
    applyPose(model, reference);
    model.root.p = p;
    // La mesh è già scolpita nella postura e nel rollio della tavola: lo
    // yaw agisce sul volume intero come rotazione globale.  Ricomporlo con
    // gli angoli di Eulero del root torceva silhouette e turning -> rear.
    const refYaw = Number(reference.yaw) || 0;
    model.pre = mRotY(yaw - refYaw);
  }

  function worldMatricesFor(model) {
    const worlds = {};
    (function walk(b, parent) {
      const world = mMultiply(parent, mCompose(b.p, b.r, b.bs));
      worlds[b.name] = world;
      b.children.forEach(c => walk(c, world));
    })(model.root, model.pre || mIdentity());
    return worlds;
  }

  function rigidInverse(m) {
    // In bind pose la scala è unitaria: inversa rigida stabile.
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
    const colors = header.vertex_colors ? floatArray(n * 3) : null;
    // UV alternative per l'esportazione ortografica del renderer desktop.
    const orthoUVs = header.orthographic_uvs ? floatArray(n * 2) : null;
    return { header, positions, normals, uvs, boneIndices, boneWeights,
             frontIndices, backIndices, colors, orthoUVs };
  }

  function getAsset(who, state) {
    const key = `${who}_${state}`;
    if (ASSET_CACHE[key] !== undefined) return ASSET_CACHE[key];
    const encoded = assetData()[key];
    // Il bundle del personaggio può arrivare dopo il primo controllo:
    // un null definitivo terrebbe spenta per sempre la mesh di riposo
    // (il blocco mobile/idle). Finché il dato non è arrivato non si
    // memorizza nulla; appena arriva, la stessa chiamata lo decodifica.
    if (!encoded) return null;
    const buffer = decodeBase64(encoded);
    if (!buffer) return null;
    ASSET_CACHE[key] = parseP3D(buffer);
    return ASSET_CACHE[key];
  }

  function assetBind(asset) {
    if (asset._bind) return asset._bind;
    const model = buildModel(asset.header.who);
    const reference = Object.assign({}, asset.header.reference || {});
    applyPose(model, reference);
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

  function projectedBounds(positions, vp) {
    let minx = Infinity, maxx = -Infinity, miny = Infinity, maxy = -Infinity;
    for (let i = 0; i < positions.length; i += 3) {
      const x = positions[i], y = positions[i + 1], z = positions[i + 2];
      const cw = vp[3] * x + vp[7] * y + vp[11] * z + vp[15];
      if (cw <= 0.02) continue;
      const cx = vp[0] * x + vp[4] * y + vp[8] * z + vp[12];
      const cy = vp[1] * x + vp[5] * y + vp[9] * z + vp[13];
      const nx = cx / cw, ny = cy / cw;
      minx = Math.min(minx, nx); maxx = Math.max(maxx, nx);
      miny = Math.min(miny, ny); maxy = Math.max(maxy, ny);
    }
    return { minx, maxx, miny, maxy };
  }
  function screenFrame(positions, worlds, vp, w, h, lifted, falling, framePositions) {
    // Il centro e il suolo seguono la posa corrente, ma la scala no: ricalcolarla
    // sul bounding box di ogni fotogramma faceva crescere il pet mentre si
    // voltava (la camminata passava da 97 a 184 px di altezza). La taglia
    // fisica deriva dalla tavola/mesh di riferimento, che ha la stessa scala
    // mondo→pixel per tutte le pose del personaggio.
    const current = projectedBounds(positions, vp);
    const reference = projectedBounds(framePositions || positions, vp);
    const ground = [vp[12] / vp[15], vp[13] / vp[15]];
    const desiredY = -1 + 2 * 12 / h;
    if (!isFinite(current.minx)) {
      return { center: [0, ground[1]], offset: [0, desiredY], scale: 1 };
    }
    const minx = current.minx, maxx = current.maxx;
    const miny = current.miny, maxy = current.maxy;
    const refWidth = Math.max(0.001, reference.maxx - reference.minx);
    const refHeight = Math.max(0.001, reference.maxy - reference.miny);
    let scale = Math.min(1, (2 * (w - 20) / w) / refWidth,
                            (2 * (h - 22) / h) / refHeight);
    // Le articolazioni possono sporgere di qualche pixel oltre la posa di
    // riferimento: un piccolo margine evita tagli senza riattivare il
    // continuo "zoom" del vecchio fit per fotogramma.
    scale *= 0.96;
    if (lifted || falling) {
      // L'inquadratura contiene SEMPRE l'intero volume. Il vecchio aggancio
      // alla collottola portava la presa in alto e rimpiccioliva o tagliava
      // il resto del corpo: durante risalita e penzolamento sparivano testa,
      // zampe e coda. Ora la presa resta naturale e il peluche è intero.
      return { center: [(minx + maxx) * 0.5, (miny + maxy) * 0.5],
               offset: [0, 0], scale };
    }
    // Ancoriamo il punto più basso reale, non l'origine del mondo: piccole
    // rotazioni di zampe e respirazione non devono spingere i piedi fuori
    // dal canvas. Il personaggio resta intero in ogni posa.
    return { center: [(minx + maxx) * 0.5, miny],
             offset: [0, desiredY], scale };
  }

  const VERTEX_SHADER = [
    "attribute vec3 aPosition; attribute vec3 aNormal; attribute vec2 aUV;",
    "attribute vec3 aColor;",
    "uniform mat4 uViewProj; uniform vec2 uCenter; uniform vec2 uOffset;",
    "uniform float uScale; uniform vec4 uUVRect;",
    "varying vec3 vNormal; varying vec3 vWorld; varying vec2 vUV;",
    "varying vec3 vColor;",
    "void main(){",
    " vec4 w = vec4(aPosition,1.0);",
    " vWorld = aPosition; vNormal = aNormal; vColor = aColor;",
    " vUV = vec2(uUVRect.x + aUV.x*uUVRect.z,",
    "   1.0-uUVRect.y-uUVRect.w+aUV.y*uUVRect.w);",
    " vec4 clip = uViewProj*w;",
    " vec2 centered = (clip.xy-uCenter*clip.w)*uScale+uOffset*clip.w;",
    " gl_Position = vec4(-centered.x,centered.y,clip.z,clip.w); }"
  ].join("\n");
  const FRAGMENT_SHADER = [
    "precision mediump float; uniform sampler2D uTexture;",
    "uniform vec3 uEye; uniform float uTexStrength;",
    "uniform float uTint; uniform float uFur; uniform float uAngry;",
    "uniform float uVertexColors;",
    "varying vec3 vNormal; varying vec3 vWorld; varying vec2 vUV;",
    "varying vec3 vColor;",
    "void main(){",
    " vec4 texel = texture2D(uTexture,vUV);",
    " if(texel.a < 0.05) discard;",
    " vec3 n = normalize(vNormal);",
    " vec3 viewDir = normalize(uEye-vWorld);",
    " if(dot(n,viewDir) <= 0.0) discard;",
    " vec3 lightDir = normalize(vec3(0.35,0.78,0.52));",
    " float diff = max(dot(n,lightDir),0.0);",
    " float hemi = 0.5+0.5*n.y;",
    " float rim = pow(1.0-max(dot(n,viewDir),0.0),2.4);",
    " float strand = sin(vWorld.x*31.0+sin(vWorld.y*17.0))*",
    "   sin(vWorld.z*27.0+vWorld.y*13.0);",
    " vec3 albedo = mix(texel.rgb*uTexStrength, vColor, uVertexColors);",
    " vec3 col = albedo*(0.94+0.06*diff);",
    " col = mix(col, col*vec3(1.18,0.54,0.44)+vec3(0.10,0.0,0.0),",
    "   clamp(uAngry,0.0,1.0)*0.52);",
    " col *= 1.0+strand*0.004*uFur;",
    " col += rim*0.018*vec3(1.0,0.92,0.82)*uFur;",
    " float spec = pow(max(dot(reflect(-lightDir,n),viewDir),0.0),32.0);",
    " col += spec*0.025;",
    " gl_FragColor = vec4(col,texel.a); }"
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
      // Sul telefono non decodifichiamo e scarichiamo tutte le pose di tutti i
      // personaggi appena si apre la pagina. Il primo fotogramma ha bisogno
      // soltanto del riposo e del blink; le altre pelli vengono caricate da
      // isReady()/render() appena lo stato le richiede. Questo evita il
      // congelamento iniziale e il picco di memoria al cambio personaggio.
      const asset = getAsset(this.who, "base");
      if (!asset) return;
      this._texture(asset.header.front_texture);
      this._texture(asset.header.back_texture);
      if (asset.header.blink_texture) this._texture(asset.header.blink_texture);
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
        color: gl.getAttribLocation(program, "aColor"),
        vertexColors: gl.getUniformLocation(program, "uVertexColors"),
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
      gl.enableVertexAttribArray(this.loc.color);
      gl.uniform1i(this.loc.texture, 0);
      return program;
    }
    setCharacter(who) {
      if (who === this.who) return;
      this.model = buildModel(who);
      this.who = who;
      this._glMeshes = {};
      if (this.gl) {
        for (const entry of Object.values(this.textureCache)) {
          if (entry && entry.texture) this.gl.deleteTexture(entry.texture);
        }
        this.textureCache = {};
      }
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
      return screenFrame(positions, worlds, vp, w, h, lifted, falling,
        asset.positions);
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
        color: asset.colors ? make(asset.colors, gl.ARRAY_BUFFER) : null,
        front: make(asset.frontIndices, gl.ELEMENT_ARRAY_BUFFER),
        back: make(asset.backIndices, gl.ELEMENT_ARRAY_BUFFER),
        frontCount: asset.frontIndices.length,
        backCount: asset.backIndices.length
      };
      this._glMeshes[key] = mesh;
      return mesh;
    }
    isReady(state) {
      const name = skinNameForState(state, this.who);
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
      gl.uniform1f(this.loc.vertexColors, asset.colors ? 1 : 0);
      if (mesh.color) {
        gl.enableVertexAttribArray(this.loc.color);
        gl.bindBuffer(gl.ARRAY_BUFFER, mesh.color);
        gl.vertexAttribPointer(this.loc.color, 3, gl.FLOAT, false, 0, 0);
      } else {
        // Un attributo abilitato senza buffer rende drawElements invalido;
        // con la texture originale il colore arriva da uTexture e aColor è
        // una costante. Disabilitare l'array usa correttamente il valore 3f.
        gl.disableVertexAttribArray(this.loc.color);
        gl.vertexAttrib3f(this.loc.color, 1, 1, 1);
      }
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
      const stateName = skinNameForState(state, this.who);
      const asset = getAsset(this.who, stateName);
      if (!asset) return false;
      const front = this._texture(asset.header.front_texture);
      const back = this._texture(asset.header.back_texture);
      if (!front || !back) return false;
      if (front.failed || back.failed) return false;
      if (!front.ready || !back.ready) {
        // La posa successiva sta arrivando: conserviamo l'ultimo frame 3D
        // valido invece di far lampeggiare la sprite o spegnere il canvas.
        // Se il caricamento fallisce davvero, failed riporta al fallback.
        return true;
      }
      this._angry = !!state.angry;
      const blink = this._blinkTexture(asset, state);
      applyAssetPose(this.model, state, stateName, asset);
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
      const proj = mOrthographic(32 * Math.PI / 180, w / h, 0.1, 30,
      Math.hypot(CAMERA_EYE[0] - CAMERA_TARGET[0],
                 CAMERA_EYE[1] - CAMERA_TARGET[1],
                 CAMERA_EYE[2] - CAMERA_TARGET[2]));
      const view = mLookAt(CAMERA_EYE, CAMERA_TARGET, [0, 1, 0]);
      const vp = mMultiply(proj, view);
      gl.uniformMatrix4fv(this.loc.vp, false, new Float32Array(vp));
      gl.uniform3fv(this.loc.eye, new Float32Array(CAMERA_EYE));
      const frame = screenFrame(positions, worlds, vp, w, h,
        !!state.lifting, !!state.falling, asset.positions);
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
      // Sul telefono non decodifichiamo e scarichiamo tutte le pose di tutti i
      // personaggi appena si apre la pagina. Il primo fotogramma ha bisogno
      // soltanto del riposo e del blink; le altre pelli vengono caricate da
      // isReady()/render() appena lo stato le richiede. Questo evita il
      // congelamento iniziale e il picco di memoria al cambio personaggio.
      const asset = getAsset(this.who, "base");
      if (!asset) return;
      this._texture(asset.header.front_texture);
      this._texture(asset.header.back_texture);
      if (asset.header.blink_texture) this._texture(asset.header.blink_texture);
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
      const name = skinNameForState(state, this.who);
      const asset = getAsset(this.who, name);
      if (!asset) return false;
      const front = this._texture(asset.header.front_texture);
      const back = this._texture(asset.header.back_texture);
      return !!(front && front.ready && back && back.ready);
    }
    _screenFrame(worlds, vp, w, h, lifted, falling, asset, state) {
      const use = asset || getAsset(this.who, skinNameForState(state, this.who));
      if (!use) return { center: [0, 0], offset: [0, 0], scale: 1 };
      const positions = skinAsset(this, use, worlds);
      return screenFrame(positions, worlds, vp, w, h, lifted, falling,
        use.positions);
    }
    _raster(image, positions, normals, uvs, faces, texture, frame, vp, w, h,
            zbuffer, eye, colors) {
      const data = image.data;
      const tw = texture.width, th = texture.height, tex = texture.data;
      const focal = (h * 0.5) / Math.tan(32 * Math.PI / 180 / 2);
      for (let i = 0; i < faces.length; i += 3) {
        const ia = faces[i] * 3, ib = faces[i + 1] * 3, ic = faces[i + 2] * 3;
        const project = p => {
          const x = p[0], y = p[1], z = p[2];
          const cx = vp[0] * x + vp[4] * y + vp[8] * z + vp[12];
          const cy = vp[1] * x + vp[5] * y + vp[9] * z + vp[13];
          const cz = vp[2] * x + vp[6] * y + vp[10] * z + vp[14];
          const cw = vp[3] * x + vp[7] * y + vp[11] * z + vp[15];
          const d = Math.max(0.02, cw);
          const nx = (cx / d - frame.center[0]) * frame.scale + frame.offset[0];
          const ny = (cy / d - frame.center[1]) * frame.scale + frame.offset[1];
          // In proiezione ortografica cw è costante: la profondità arriva
          // dalla coordinata Z clip, altrimenti lo z-buffer terrebbe solo il
          // primo triangolo e il fallback software perderebbe il volume.
          const depth = Math.abs(cw - 1) < 1e-6 ? cz / d : cw;
          return [(-nx * 0.5 + 0.5) * w, (0.5 - ny * 0.5) * h, depth];
        };
        const a = project([positions[ia], positions[ia + 1], positions[ia + 2]]);
        const b = project([positions[ib], positions[ib + 1], positions[ib + 2]]);
        const c = project([positions[ic], positions[ic + 1], positions[ic + 2]]);
        const ux = positions[ib] - positions[ia];
        const uy = positions[ib + 1] - positions[ia + 1];
        const uz = positions[ib + 2] - positions[ia + 2];
        const vx = positions[ic] - positions[ia];
        const vy = positions[ic + 1] - positions[ia + 1];
        const vz = positions[ic + 2] - positions[ia + 2];
        const fnx = uy * vz - uz * vy;
        const fny = uz * vx - ux * vz;
        const fnz = ux * vy - uy * vx;
        const fcx = (positions[ia] + positions[ib] + positions[ic]) / 3;
        const fcy = (positions[ia + 1] + positions[ib + 1] + positions[ic + 1]) / 3;
        const fcz = (positions[ia + 2] + positions[ib + 2] + positions[ic + 2]) / 3;
        if (fnx * (eye[0] - fcx) + fny * (eye[1] - fcy) +
            fnz * (eye[2] - fcz) <= 0) continue;
        const area = (b[0] - a[0]) * (c[1] - a[1]) -
                     (b[1] - a[1]) * (c[0] - a[0]);
        if (area <= 0) continue;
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
            let cr, cg, cb, alpha = 255;
            if (colors) {
              cr = wa * colors[ia] + wb * colors[ib] + wc * colors[ic];
              cg = wa * colors[ia + 1] + wb * colors[ib + 1] + wc * colors[ic + 1];
              cb = wa * colors[ia + 2] + wb * colors[ib + 2] + wc * colors[ic + 2];
            } else {
              const u = wa * uvs[ia / 3 * 2] + wb * uvs[ib / 3 * 2] +
                        wc * uvs[ic / 3 * 2];
              const v = wa * uvs[ia / 3 * 2 + 1] + wb * uvs[ib / 3 * 2 + 1] +
                        wc * uvs[ic / 3 * 2 + 1];
              const tx = Math.max(0, Math.min(tw - 1, Math.floor(u * (tw - 1))));
              const ty = Math.max(0, Math.min(th - 1,
                                  Math.floor((1 - v) * (th - 1))));
              const ti = (ty * tw + tx) * 4;
              if (tex[ti + 3] < 13) continue;
              cr = tex[ti] / 255; cg = tex[ti + 1] / 255; cb = tex[ti + 2] / 255;
              alpha = tex[ti + 3];
            }
            const nx = wa * normals[ia] + wb * normals[ib] + wc * normals[ic];
            const ny = wa * normals[ia + 1] + wb * normals[ib + 1] +
                       wc * normals[ic + 1];
            const nz = wa * normals[ia + 2] + wb * normals[ib + 2] +
                       wc * normals[ic + 2];
            const nl = Math.hypot(nx, ny, nz) || 1;
            const diffuse = Math.max(0, (nx * 0.35 + ny * 0.78 + nz * 0.52) / nl);
            const shade = 0.94 + 0.06 * diffuse;
            zbuffer[zi] = z;
            const di = zi * 4;
            data[di] = Math.min(255, cr * 255 * shade);
            data[di + 1] = Math.min(255, cg * 255 * shade);
            data[di + 2] = Math.min(255, cb * 255 * shade);
            data[di + 3] = alpha;
          }
        }
      }
    }
    render(state) {
      const stateName = skinNameForState(state, this.who);
      const asset = getAsset(this.who, stateName);
      if (!asset) return false;
      const front = this._texture(asset.header.front_texture);
      const back = this._texture(asset.header.back_texture);
      if (!front || !back) return false;
      if (front.failed || back.failed) return false;
      if (!front.ready || !back.ready) {
        // La posa successiva sta arrivando: conserviamo l'ultimo frame 3D
        // valido invece di far lampeggiare la sprite o spegnere il canvas.
        // Se il caricamento fallisce davvero, failed riporta al fallback.
        return true;
      }
      applyAssetPose(this.model, state, stateName, asset);
      const worlds = this._worldMatrices();
      const positions = skinAsset(this, asset, worlds);
      const dpr = Math.min(1.5, global.devicePixelRatio || 1);
      const w = Math.max(2, Math.round((this.canvas.clientWidth || 360) * dpr));
      const h = Math.max(2, Math.round((this.canvas.clientHeight || 400) * dpr));
      if (this.canvas.width !== w || this.canvas.height !== h) {
        this.canvas.width = w; this.canvas.height = h;
      }
      const proj = mOrthographic(32 * Math.PI / 180, w / h, 0.1, 30,
      Math.hypot(CAMERA_EYE[0] - CAMERA_TARGET[0],
                 CAMERA_EYE[1] - CAMERA_TARGET[1],
                 CAMERA_EYE[2] - CAMERA_TARGET[2]));
      const view = mLookAt(CAMERA_EYE, CAMERA_TARGET, [0, 1, 0]);
      const vp = mMultiply(proj, view);
      const frame = screenFrame(positions, worlds, vp, w, h,
        !!state.lifting, !!state.falling, asset.positions);
      const image = this.ctx.createImageData ? this.ctx.createImageData(w, h) :
        { data: new Uint8ClampedArray(w * h * 4), width: w, height: h };
      const zbuffer = new Float32Array(w * h);
      zbuffer.fill(-1e9);
      const uvs = asset.orthoUVs || asset.uvs;
      this._raster(image, positions, this._normals, uvs,
        asset.frontIndices, front, frame, vp, w, h, zbuffer, CAMERA_EYE,
        asset.colors);
      this._raster(image, positions, this._normals, uvs,
        asset.backIndices, back, frame, vp, w, h, zbuffer, CAMERA_EYE,
        asset.colors);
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
    stateNameFor: skinNameForState,
    skinAsset,
    matrices: { mIdentity, mMultiply, mCompose, mPerspective, mOrthographic, mLookAt },
    shapes: { sphere: makeSphere, cylinder: makeCylinder }
  };
})(typeof window !== "undefined" ? window : globalThis);
