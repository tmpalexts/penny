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
vm.runInContext(
  fs.readFileSync(path.join(root, "penny", "rig3d_assets.js"), "utf8"), context);
vm.runInContext(fs.readFileSync(path.join(root, "penny", "rig3d.js"), "utf8"), context);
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
for (const who of ["nina", "buddy", "penny"]) {
  const renderer = context.PennyRig3D.create(canvas, who,
    { textureBase: "assets/textures" });
  if (!renderer) throw new Error(`${who}: renderer non creato`);
  const model = context.PennyRig3D.buildModel(who);
  const textured = Object.values(model.bones).filter(b => b.mesh && b.mesh.texture);
  if (textured.length < (who === "penny" ? 8 : 19)) {
    throw new Error(`${who}: pelle originale non assegnata alle ossa`);
  }
  for (const b of textured) {
    if (!b.mesh.texture.source || !b.mesh.texture.rect) {
      throw new Error(`${who}/${b.name}: texture incompleta`);
    }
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
      context.PennyRig3D.matrices.mLookAt([3.4, 2.5, 6.3], [0, 1.2, 0], [0, 1, 0]));
    const gripFrame = renderer._screenFrame(worlds, vp, 190, 210, true, false);
    if (Math.abs(gripFrame.offset[1] - (1 - 24 / 210)) > 1e-6) {
      throw new Error(`${who}: la presa non resta sul punto della collottola`);
    }
    if (gripFrame.scale < 0.72) {
      throw new Error(`${who}: sollevamento troppo rimpicciolito (${gripFrame.scale})`);
    }
    const grip = renderer._clip(vp, [worlds.scruff[12], worlds.scruff[13],
                                     worlds.scruff[14]]);
    if (Math.abs(gripFrame.center[0] - grip[0] / grip[3]) > 1e-6 ||
        Math.abs(gripFrame.center[1] - grip[1] / grip[3]) > 1e-6) {
      throw new Error(`${who}: inquadratura non ancorata alla collottola`);
    }
  }
  // Le pelli complete degli originali coprono il modello nelle pose in cui
  // prima riappariva il solido "nudo": sollevamento e rabbia.
  const skinStates = [
    ["dangle", { time: 1050, yaw: -0.25, lifting: true, lift_pose: "dangle",
       lift_progress: 1 }, `${who}_dangle`],
    ["angry", { time: 1200, yaw: -0.25, action: "think", angry: true },
     who === "buddy" ? "buddy_sad" :
       (who === "nina" ? "nina_rear" : "penny_sad")],
    ["base", { time: 0, yaw: -0.25, action: "idle" }, `${who}_idle`]
  ];
  for (const [stateName, skinState, expected] of skinStates) {
    if (!renderer.render(skinState)) throw new Error(`${who}: skin non resa`);
    const asset = context.PennyRig3D.getAsset(who, stateName);
    if (!asset || asset.header.front_texture !== expected) {
      throw new Error(`${who}/${stateName}: attesa pelle ${expected}, trovata ` +
                      `${asset && asset.header.front_texture}`);
    }
    if (!asset.header.back_texture || asset.header.vertices < 500 ||
        !asset.frontIndices.length || !asset.backIndices.length) {
      throw new Error(`${who}/${stateName}: mesh continua incompleta`);
    }
    if (!renderer.isReady(skinState)) {
      throw new Error(`${who}/${stateName}: texture non pronte`);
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
