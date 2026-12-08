/* Verifica il renderer WebGL con un contesto finto: matematica, volume e
   inquadratura devono funzionare anche senza una GPU nel test. */
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const root = path.resolve(__dirname, "..");
const context = { console, devicePixelRatio: 1 };
context.window = context;
context.atob = text => Buffer.from(text, "base64").toString("binary");
// Finto caricatore: verifica che le pelli originali arrivino davvero al
// renderer e non soltanto che il modello abbia una texture assegnata.
context.Image = class {
  constructor() { this.width = 256; this.height = 256; this.onload = null; }
  set src(value) {
    this._src = value;
    if (this.onload) this.onload();
  }
  get src() { return this._src; }
};
vm.createContext(context);
vm.runInContext(fs.readFileSync(path.join(root, "penny", "rig3d.js"), "utf8"), context);
// Il bundle lazy arriva dopo il primo controllo: quel primo null non deve
// restare in cache, altrimenti la mesh di riposo non si attiverebbe mai.
if (context.PennyRig3D.getAsset("nina", "base") !== null) {
  throw new Error("bundle caricato prima del previsto");
}
context.PennyRig3D.getAsset("nina", "base");
const gl = new Proxy({}, { get(target, key) {
  if (key === "getShaderParameter" || key === "getProgramParameter") return () => true;
  if (key === "getShaderInfoLog" || key === "getProgramInfoLog") return () => "";
  if (key === "getAttribLocation" || key === "getUniformLocation") return () => ({});
  if (key === "isContextLost") return () => false;
  if (["VERTEX_SHADER", "FRAGMENT_SHADER", "COMPILE_STATUS", "LINK_STATUS",
       "ARRAY_BUFFER", "ELEMENT_ARRAY_BUFFER", "STATIC_DRAW", "FLOAT",
       "TRIANGLES", "UNSIGNED_SHORT", "DEPTH_TEST", "LEQUAL", "CULL_FACE",
       "COLOR_BUFFER_BIT", "DEPTH_BUFFER_BIT"].includes(key)) return 1;
  return () => {};
} });
const canvas = { clientWidth: 190, clientHeight: 210, getContext: () => gl };
// Simula l'arrivo asincrono del bundle del personaggio selezionato.
vm.runInContext(
  fs.readFileSync(path.join(root, "penny", "rig3d_assets.js"), "utf8"), context);
if (!context.PennyRig3D.getAsset("nina", "base")) {
  throw new Error("il bundle lazy non ha sbloccato la mesh di riposo");
}
for (const who of ["nina", "buddy", "penny"]) {
  const renderer = context.PennyRig3D.create(canvas, who,
    { textureBase: "assets/textures" });
  if (!renderer) throw new Error(`${who}: renderer non creato`);
  const model = context.PennyRig3D.buildModel(who);
  const textured = Object.values(model.bones).filter(b => b.mesh && b.mesh.texture);
  if (who === "penny") {
    if (textured.length < 8) {
      throw new Error("penny: pelle originale non assegnata alle ossa");
    }
    for (const b of textured) {
      if (!b.mesh.texture.source || !b.mesh.texture.rect) {
        throw new Error(`penny/${b.name}: texture incompleta`);
      }
    }
  } else if (textured.length) {
    // Nina e Buddy non devono conservare nemmeno un riferimento alle
    // vecchie texture 2D per osso.
    throw new Error(`${who}: texture 2D storica ancora agganciata al modello`);
  }
  if (who !== "penny") {
    if (!model.bones.scruff || model.bones.head.parent !== model.bones.scruff) {
      throw new Error(`${who}: la testa non è appesa alla collottola`);
    }
    context.PennyRig3D.applyPose(renderer.model, {
      time: 1050, yaw: -0.25, lifting: true, lift_pose: "dangle",
      lift_progress: 1
    });
    const worlds = renderer._worldMatrices();
    const vp = context.PennyRig3D.matrices.mMultiply(
      context.PennyRig3D.matrices.mPerspective(32 * Math.PI / 180, 190 / 210, 0.1, 30),
      context.PennyRig3D.matrices.mLookAt([4.8, 2.6, 4.8], [0.12, 1.25, 0], [0, 1, 0]));
    const state = { time: 1050, yaw: -0.25, lifting: true, lift_pose: "dangle",
                    lift_progress: 1 };
    const frame = renderer._screenFrame(worlds, vp, 190, 210, true, false);
    if (!frame.center.every(Number.isFinite) || !Number.isFinite(frame.scale) ||
        frame.scale <= 0 || frame.scale > 1) {
      throw new Error(`${who}: inquadratura del sollevamento non valida`);
    }
    if (Math.abs(frame.offset[0]) > 1e-6 || Math.abs(frame.offset[1]) > 1e-6) {
      throw new Error(`${who}: il sollevamento deve contenere tutto il corpo`);
    }
    // La scala non deve cambiare quando il modello ruota: prima il fit per
    // fotogramma faceva crescere/restringere il pet durante la svolta.
    context.PennyRig3D.applyPose(renderer.model,
      { time: 1000, yaw: -0.25, action: "idle", reduced: true });
    const frontFrame = renderer._screenFrame(
      renderer._worldMatrices(), vp, 190, 210, false, false);
    context.PennyRig3D.applyPose(renderer.model,
      { time: 1000, yaw: 1.57, action: "idle", reduced: true });
    const sideFrame = renderer._screenFrame(
      renderer._worldMatrices(), vp, 190, 210, false, false);
    if (Math.abs(frontFrame.scale - sideFrame.scale) > 1e-9) {
      throw new Error(`${who}: la taglia cambia durante la rotazione`);
    }
    const turningState = context.PennyRig3D.stateNameFor({
      who, action: "walk", moving: true, turning: true, walk_frame: 1,
      time: 1000, yaw: 1.0
    }, who);
    if (turningState !== "walk2") {
      throw new Error(`${who}: la svolta sostituisce la mesh con ${turningState}`);
    }
    if (who !== "penny") {
      const offset = who === "nina" ? 0.3 : 1.8;
      const blinkState = context.PennyRig3D.stateNameFor({
        who, action: "idle", time: (4.49 - offset) * 1000, yaw: -0.25
      }, who);
      if (blinkState !== "blink") {
        throw new Error(`${who}: palpebra 3D non selezionata (${blinkState})`);
      }
      const happyBlink = context.PennyRig3D.stateNameFor({
        who, action: "idle", time: (4.49 - offset) * 1000, yaw: -0.25,
        happy: true
      }, who);
      if (happyBlink !== "happy") {
        throw new Error(`${who}: il blink sostituisce la posa felice`);
      }
    }
    const rearState = context.PennyRig3D.stateNameFor({
      who, action: "rear", turning: false, time: 1000, yaw: 1.0
    }, who);
    if (rearState !== "rear") {
      throw new Error(`${who}: la posa rear originale non viene usata`);
    }
    // Verifica d'insieme, separata dall'idle: durante la svolta la mesh di
    // camminata ruota; la mesh rear subentra solo all'azione rear vera.
    const turning = { who, time: 1000, yaw: 1.0, action: "walk",
                      moving: true, turning: true, walk_frame: 1 };
    const afterTurn = { who, time: 1016, yaw: 1.0, action: "rear",
                        moving: false, turning: false, reduced: true };
    if (!renderer.render(turning)) {
      throw new Error(`${who}: svolta non resa`);
    }
    const turnedPre = renderer.model.pre.slice();
    const oppositeTurn = Object.assign({}, turning, { yaw: -0.25 });
    if (!renderer.render(oppositeTurn)) {
      throw new Error(`${who}: svolta opposta non resa`);
    }
    if (turnedPre.every((v, i) => Math.abs(v - renderer.model.pre[i]) < 1e-7)) {
      throw new Error(`${who}: la mesh non ruota davvero durante il turning`);
    }
    if (!renderer.render(turning) || !renderer.render(afterTurn)) {
      throw new Error(`${who}: transizione turning -> rear non resa`);
    }
    if (context.PennyRig3D.stateNameFor(afterTurn, who) !== "rear") {
      throw new Error(`${who}: dopo la svolta non viene resa la posa rear`);
    }
    const asset = context.PennyRig3D.getAsset(who, "dangle");
    const positions = context.PennyRig3D.skinAsset(renderer, asset, worlds);
    let minx = Infinity, maxx = -Infinity, miny = Infinity, maxy = -Infinity;
    for (let i = 0; i < positions.length; i += 3) {
      const x = positions[i], y = positions[i + 1], z = positions[i + 2];
      const cx = vp[0] * x + vp[4] * y + vp[8] * z + vp[12];
      const cy = vp[1] * x + vp[5] * y + vp[9] * z + vp[13];
      const cw = vp[3] * x + vp[7] * y + vp[11] * z + vp[15];
      if (cw <= 0.02) continue;
      const nx = (cx / cw - frame.center[0]) * frame.scale + frame.offset[0];
      const ny = (cy / cw - frame.center[1]) * frame.scale + frame.offset[1];
      minx = Math.min(minx, nx); maxx = Math.max(maxx, nx);
      miny = Math.min(miny, ny); maxy = Math.max(maxy, ny);
    }
    if (minx < -1.01 || maxx > 1.01 || miny < -1.01 || maxy > 1.01) {
      throw new Error(`${who}: modello tagliato nel sollevamento ` +
        `(${minx}, ${miny})-(${maxx}, ${maxy})`);
    }
  }
  // Nina e Buddy usano i materiali dei GLB forniti (colore per vertice);
  // Penny conserva invece la pelle originale sul volume chiuso.
  const expectedTextures = {
    nina: {
      base: "p3d_white", dangle: "p3d_white", angry: "p3d_white",
      laugh: "p3d_white", dance: "p3d_white", belly: "p3d_white"
    },
    buddy: {
      base: "p3d_white", dangle: "p3d_white", angry: "p3d_white",
      laugh: "p3d_white", dance: "p3d_white", belly: "p3d_white"
    },
    penny: {
      base: "penny_idle", dangle: "penny_dangle", angry: "penny_angry",
      laugh: "penny_laugh", dance: "penny_dance", belly: "penny_belly"
    }
  };
  const skinStates = [
    ["dangle", { time: 1050, yaw: -0.25, lifting: true, lift_pose: "dangle",
       lift_progress: 1 }],
    ["angry", { time: 1200, yaw: -0.25, action: "think", angry: true }],
    ["laugh", { time: 900, yaw: -0.25, action: "laugh" }],
    ["dance", { time: 900, yaw: -0.25, action: "dance" }],
    ["belly", { time: 900, yaw: -0.25, action: "belly" }],
    ["base", { time: 0, yaw: -0.25, action: "idle" }]
  ];
  for (const [stateName, skinState] of skinStates) {
    if (!renderer.render(skinState)) throw new Error(`${who}: modello non reso`);
    const asset = context.PennyRig3D.getAsset(who, stateName);
    const expected = expectedTextures[who][stateName];
    const provided = who === "nina" || who === "buddy";
    if (!asset || asset.header.front_texture !== expected ||
        asset.header.back_texture !== (provided ? expected : `${expected}_back`)) {
      throw new Error(`${who}/${stateName}: materiale non applicato`);
    }
    if (provided) {
      if (asset.header.geometry !== "provided_gltf_rig" ||
          !asset.header.source_model ||
          !fs.existsSync(path.join(root, asset.header.source_model)) ||
          !asset.header.source_clip ||
          asset.header.material !== "vertex_colors" ||
          asset.header.vertex_colors !== true ||
          asset.header.static_pose !== true ||
          !asset.colors || asset.colors.length !== asset.header.vertices * 3) {
        throw new Error(`${who}/${stateName}: modello glTF fornito non valido`);
      }
    } else if (!asset.header.original_source ||
        !/^(nina|buddy|penny)_(idle|happy|sad|thinking|sleep|walk[123]|rear|groom|play|doodle|dangle|blink)$/.test(
          asset.header.original_source)) {
      throw new Error(`${who}/${stateName}: provenienza originale non valida`);
    }
    if (asset.header.kind !== "continuous_plush_mesh" ||
        (provided ? asset.header.material !== "vertex_colors"
                  : asset.header.material !== "original_texture") ||
        asset.header.vertices < 800 ||
        (provided ? asset.colors === null : asset.colors !== null) ||
        !asset.frontIndices.length ||
        (!provided && !asset.backIndices.length)) {
      throw new Error(`${who}/${stateName}: mesh continua incompleta`);
    }
    if (!renderer.isReady(skinState)) {
      throw new Error(`${who}/${stateName}: materiale non pronto`);
    }
  }
  const loaded = Object.values(renderer.textureCache || {})
    .filter(entry => entry.ready);
  if (!loaded.length) throw new Error(`${who}: texture originali non caricate`);
  const sphere = context.PennyRig3D.shapes.sphere(4, 6);
  if (!sphere.uv || sphere.uv.length !== sphere.pos.length / 3 * 2) {
    throw new Error("UV della pelle mancanti");
  }
  for (const yaw of [-0.25, Math.PI / 2, Math.PI]) {
    context.PennyRig3D.applyPose(renderer.model, {
      time: 1200, yaw, action: "idle", moving: false
    });
    const worlds = renderer._worldMatrices();
    const vp = context.PennyRig3D.matrices.mMultiply(
      context.PennyRig3D.matrices.mPerspective(32 * Math.PI / 180, 190 / 210, 0.1, 30),
      context.PennyRig3D.matrices.mLookAt([3.4, 2.5, 6.3], [0, 1.2, 0], [0, 1, 0]));
    const frame = renderer._screenFrame(worlds, vp, 190, 210);
    if (!frame.center.every(Number.isFinite) || !Number.isFinite(frame.scale)) {
      throw new Error(`${who}: inquadratura non valida`);
    }
    if (frame.scale <= 0 || frame.scale > 1) throw new Error(`${who}: scala non valida`);
    if (!renderer.render({ time: 1200, yaw, action: "idle" })) {
      throw new Error(`${who}: rendering fallito`);
    }
  }
}
// Se WebGL è assente resta un modello 3D disegnato su canvas, mai una carta.
const gradient = () => ({ addColorStop() {} });
const flat = {
  clearRect() {}, beginPath() {}, moveTo() {}, lineTo() {}, closePath() {},
  fill() {}, stroke() {}, createRadialGradient: gradient,
  createLinearGradient: gradient
};
context.OffscreenCanvas = class {
  constructor(width, height) { this.width = width; this.height = height; }
  getContext() {
    return {
      drawImage() {},
      getImageData(width, height) {
        return { data: new Uint8ClampedArray(width * height * 4) };
      }
    };
  }
};
const softCanvas = { clientWidth: 190, clientHeight: 210,
                     getContext: kind => kind === "2d" ? flat : null };
for (const who of ["nina", "buddy", "penny"]) {
  const soft = context.PennyRig3D.create(softCanvas, who,
    { textureBase: "assets/textures" });
  if (!soft || soft.kind !== "canvas2d") throw new Error(`${who}: riserva 3D assente`);
  for (const pose of ["lift", "rise", "dangle", "dangle_left",
                      "dangle_right", "held", "held_left", "held_right",
                      "fall", "fall_left", "fall_right"]) {
    if (!soft.render({ time: 1200, yaw: 0.4, lifting: true, lift_pose: pose })) {
      throw new Error(`${who}/${pose}: rendering 2D volumetrico fallito`);
    }
  }
}
// Penny poggia sul piano: la punta non resta sospesa.
const penny = context.PennyRig3D.buildModel("penny");
context.PennyRig3D.applyPose(penny, { time: 0, yaw: 0, action: "idle" });
const bottom = context.PennyRig3D.modelBottom(penny);
if (bottom === undefined) throw new Error("modelBottom non esportato");
if (Math.abs(bottom) > 0.02) throw new Error(`Penny sospesa: base=${bottom}`);
console.log("web rig3d ok (scheletro, volume, inquadratura, tre personaggi, riserva 3D)");
