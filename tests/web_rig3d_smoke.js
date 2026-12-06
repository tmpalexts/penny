/* Verifica il renderer WebGL con un contesto finto: matematica, volume e
   inquadratura devono funzionare anche senza una GPU nel test. */
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const root = path.resolve(__dirname, "..");
const context = { console, devicePixelRatio: 1 };
vm.createContext(context);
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
  const renderer = context.PennyRig3D.create(canvas, who);
  if (!renderer) throw new Error(`${who}: renderer non creato`);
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
const softCanvas = { clientWidth: 190, clientHeight: 210,
                     getContext: kind => kind === "2d" ? flat : null };
for (const who of ["nina", "buddy", "penny"]) {
  const soft = context.PennyRig3D.create(softCanvas, who);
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
