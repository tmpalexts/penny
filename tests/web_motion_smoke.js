/* Test senza dipendenze: esegue la vera demo con un DOM minimo e simula
   pointerdown/move/up, caduta, cambio personaggio e immagini mancanti. */
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const root = path.resolve(__dirname, "..");
const html = fs.readFileSync(path.join(root, "docs", "index.html"), "utf8");

class ClassList {
  constructor(el) { this.el = el; this.values = new Set(); }
  add(...names) { names.forEach(n => this.values.add(n)); this.sync(); }
  remove(...names) { names.forEach(n => this.values.delete(n)); this.sync(); }
  toggle(name, force) {
    const on = force === undefined ? !this.values.has(name) : !!force;
    on ? this.values.add(name) : this.values.delete(name);
    this.sync();
    return on;
  }
  contains(name) { return this.values.has(name); }
  sync() { this.el._className = [...this.values].join(" "); }
}
class El {
  constructor(tag, id) {
    this.tagName = tag.toUpperCase(); this.id = id || "";
    this.style = {}; this.dataset = {}; this.children = [];
    this.listeners = {}; this.offsetHeight = 150; this.offsetWidth = 150;
    this.classList = new ClassList(this); this._className = "";
    this.textContent = ""; this.innerHTML = ""; this.src = "";
    this.parentNode = null; this.hidden = false;
  }
  set className(v) {
    this._className = String(v || "");
    this.classList.values = new Set(this._className.split(/\s+/).filter(Boolean));
  }
  get className() { return this._className; }
  addEventListener(name, fn) { (this.listeners[name] ||= []).push(fn); }
  removeEventListener(name, fn) {
    this.listeners[name] = (this.listeners[name] || []).filter(f => f !== fn);
  }
  dispatchEvent(event) {
    event.target = event.target || this;
    event.currentTarget = this;
    event.preventDefault = event.preventDefault || function () {};
    (this.listeners[event.type] || []).slice().forEach(fn => fn(event));
    return true;
  }
  appendChild(child) { child.parentNode = this; this.children.push(child); return child; }
  removeChild(child) {
    this.children = this.children.filter(c => c !== child); child.parentNode = null;
  }
  remove() { if (this.parentNode) this.parentNode.removeChild(this); }
  contains(child) { return child === this || this.children.includes(child); }
  setAttribute(name, value) {
    if (name === "aria-label") this.ariaLabel = value;
    else this[name] = String(value);
  }
  getAttribute(name) { return name === "aria-label" ? this.ariaLabel : this[name]; }
  setPointerCapture() {}
  releasePointerCapture() {}
  focus() {}
  getBoundingClientRect() {
    return { left: 0, top: 0, width: this.offsetWidth, height: this.offsetHeight,
             right: this.offsetWidth, bottom: this.offsetHeight };
  }
}

const elements = new Map();
for (const match of html.matchAll(/\bid="([^"]+)"/g)) elements.set(match[1], new El("div", match[1]));
const document = {
  documentElement: new El("html"), body: new El("body"),
  hidden: false, visibilityState: "visible",
  getElementById(id) { if (!elements.has(id)) elements.set(id, new El("div", id)); return elements.get(id); },
  createElement(tag) { return new El(tag); },
  createTextNode(text) { const e = new El("#text"); e.textContent = text; return e; },
  querySelectorAll(sel) {
    if (sel === ".sw") return ["sw-nina", "sw-buddy", "sw-penny"].map(id => elements.get(id));
    return [];
  },
  querySelector() { return null; }
};
document.documentElement.dataset.static = "true";
const windowListeners = {};
let audioInstances = 0;
let oscillatorStarts = 0;
class FakeAudioParam {
  setValueAtTime() {}
  exponentialRampToValueAtTime() {}
}
class FakeAudioNode { connect() {} disconnect() {} }
class FakeGain extends FakeAudioNode {
  constructor() { super(); this.gain = new FakeAudioParam(); }
}
class FakeOscillator extends FakeAudioNode {
  constructor() { super(); this.frequency = new FakeAudioParam(); this.type = "sine"; }
  start() { oscillatorStarts++; }
  stop() {}
}
class FakeAudioContext {
  constructor() { this.state = "running"; this.currentTime = 0; this.destination = new FakeAudioNode(); }
  createGain() { return new FakeGain(); }
  createOscillator() { return new FakeOscillator(); }
  resume() { this.state = "running"; return Promise.resolve(); }
}
const store = new Map();
const timers = new Map();
let timerId = 1;
const sandbox = {
  document,
  console,
  innerWidth: 1024,
  innerHeight: 768,
  location: { protocol: "https:", href: "https://example.test/" },
  navigator: { vibrate() {} },
  localStorage: {
    getItem: key => store.has(key) ? store.get(key) : null,
    setItem: (key, value) => store.set(key, String(value)),
    removeItem: key => store.delete(key)
  },
  performance: { now: () => 1000 },
  setTimeout(fn) { const id = timerId++; timers.set(id, fn); return id; },
  clearTimeout(id) { timers.delete(id); },
  setInterval() { return timerId++; },
  clearInterval() {},
  requestAnimationFrame() { return 1; },
  cancelAnimationFrame() {},
  matchMedia() { return { matches: false, addEventListener() {}, addListener() {} }; },
  Audio: class { constructor() { audioInstances++; this.volume = 1; } cloneNode() { return this; } play() { return Promise.resolve(); } },
  AudioContext: FakeAudioContext,
  addEventListener(name, fn) { (windowListeners[name] ||= []).push(fn); },
  removeEventListener(name, fn) {
    windowListeners[name] = (windowListeners[name] || []).filter(f => f !== fn);
  },
  open() {}, confirm() { return true; },
  Promise, Math, Date, JSON, Object, Array, String, Number, Boolean,
  RegExp, Map, Set, WeakMap, WeakSet, Symbol, Error, TypeError, RangeError,
  parseInt, parseFloat, isNaN, isFinite, encodeURIComponent, decodeURIComponent,
  encodeURI, decodeURI
};
sandbox.window = sandbox;
sandbox.self = sandbox;
sandbox.globalThis = sandbox;
sandbox.dispatchEvent = function (event) {
  event.target = event.target || sandbox;
  event.currentTarget = sandbox;
  event.preventDefault = event.preventDefault || function () {};
  (windowListeners[event.type] || []).slice().forEach(fn => fn(event));
  return true;
};
vm.createContext(sandbox);
// I bundle dei personaggi sono caricati uno alla volta: nel test basta
// eseguirli nel contesto finto e poi notificare il caricamento.
document.head = new El("head", "head");
document.head.appendChild = function (script) {
  const src = String(script.src || "");
  if (src && !/^https?:/.test(src)) {
    const file = path.join(root, "docs", src.replace(/^\.\//, ""));
    if (fs.existsSync(file)) {
      new vm.Script(fs.readFileSync(file, "utf8"),
        { filename: path.basename(file) }).runInContext(sandbox);
    }
  }
  if (typeof script.onload === "function") script.onload();
};
for (const match of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) {
  new vm.Script(match[1], { filename: "penny-demo-inline.js" }).runInContext(sandbox);
}
function fire(type, target, x, y, id = 1) {
  target.dispatchEvent({
    type, clientX: x, clientY: y, button: 0, buttons: type === "pointerup" ? 0 : 1,
    pointerId: id, pointerType: "mouse", isPrimary: true, preventDefault() {}
  });
}
function frames(count, start) {
  for (let i = 0; i < count; i++) {
    vm.runInContext(`tick(${start + i * 16.667})`, sandbox);
  }
}
function value(expr) { return vm.runInContext(expr, sandbox); }
function assert(condition, message) {
  if (!condition) throw new Error(message);
}
const pet = document.getElementById("pet");
const petImg = document.getElementById("petImg");

// Tutte le pose elencate nella vera build devono esistere una sola volta.
const sprites = value("Object.keys(SPRITE_DATA)");
for (const name of sprites) {
  const matches = fs.readdirSync(path.join(root, "docs", "assets", "sprites"))
    .filter(file => file.startsWith(name + "."));
  assert(matches.length === 1, `asset ${name}: ${matches.length} file`);
}
for (const name of ["nina_dangle", "buddy_dangle", "nina_sad", "buddy_sad", "penny_sad"]) {
  assert(sprites.includes(name), `posa mancante: ${name}`);
  assert(!value(`img(${JSON.stringify(name)})`).startsWith("/sprite/"), `fallback assoluto per ${name}`);
}

// Riproduce il gesto completo: presa, sollevamento, penzolamento e rilascio.
for (const who of ["nina", "buddy", "penny"]) {
  vm.runInContext(`switchChar(${JSON.stringify(who)})`, sandbox);
  value("homeTarget = null");
  fire("pointerdown", pet, 500, 500);
  fire("pointermove", sandbox, 500, 330);
  frames(14, 2000);
  assert(value("lifting"), `${who}: non risulta sollevato`);
  assert(value("liftY") > 60, `${who}: sollevamento troppo piccolo (${value("liftY")})`);
  value("liftY = 100; liftVelocity = 0; dragTargetLift = 100; dragTilt = 0; liftedAt = performance.now() - 2000");
  frames(1, 3000);
  const dangle = `${who}_dangle`;
  assert(petImg.src.includes(dangle),
    `${who}: sprite di sollevamento non caricata (${petImg.src})`);
  assert(pet.className.includes("lifted"), `${who}: classe lifted assente`);
  fire("pointerup", sandbox, 500, 330);
  assert(value("falling"), `${who}: il rilascio non avvia la caduta`);
  frames(180, 2300);
  assert(!value("falling"), `${who}: resta bloccato in aria`);
  assert(value("liftY") === 0, `${who}: non atterra sul pavimento`);
}

// Un secondo dito non deve rubare il trascinamento né far sparire il pet.
vm.runInContext('switchChar("nina")', sandbox);
fire("pointerdown", pet, 450, 500, 1);
fire("pointerdown", pet, 450, 500, 2);
fire("pointermove", sandbox, 450, 360, 1);
frames(12, 5000);
assert(value("liftY") > 40, "il trascinamento del dito primario non funziona");
fire("pointerup", sandbox, 450, 360, 2);
assert(value("ptr.down"), "il secondo dito ha interrotto il gesto");
fire("pointercancel", sandbox, 450, 360, 1);
frames(180, 5300);
assert(!value("ptr.down"), "pointercancel non rilascia il pet");
assert(value("liftY") === 0, "dopo pointercancel il pet non torna a terra");

// Se prima la posa e poi il riposo non caricano, compare la zampina locale.
vm.runInContext('recoverSprites(); lastSpriteRequest = "nina_dangle"', sandbox);
petImg.src = "assets/sprites/non-esiste.png";
petImg.dispatchEvent({ type: "error" });
assert(petImg.src.includes("nina_idle"), "manca il tentativo con la posa di riposo");
petImg.dispatchEvent({ type: "error" });
assert(petImg.src.startsWith("data:image/svg+xml"), "manca il fallback grafico locale");
assert(!petImg.src.includes("/sprite/"), "il fallback punta ancora a /sprite/");
vm.runInContext('switchChar("buddy")', sandbox);
frames(1, 9000);
assert(!petImg.src.startsWith("data:image/svg+xml"), "il cambio personaggio non riprova gli sprite");

// Accessibilità: frecce per sollevarlo, rilascio con gravità, mai sospeso.
vm.runInContext('switchChar("nina")', sandbox);
pet.dispatchEvent({ type: "keydown", key: "ArrowUp", shiftKey: false });
frames(1, 9300);
assert(value("liftY") > 0, "la freccia su non solleva il pet");
assert(value("lifting"), "la freccia su non mostra la presa");
pet.dispatchEvent({ type: "keyup", key: "ArrowUp" });
frames(180, 9320);
assert(!value("falling") && value("liftY") === 0, "il tasto rilasciato non fa atterrare il pet");

// Il modello 3D ha un vero scheletro e pose diverse per ogni personaggio.
assert(value("typeof PennyRig3D === 'object'"), "motore 3D assente");
for (const who of ["nina", "buddy", "penny"]) {
  const model = value(`PennyRig3D.buildModel(${JSON.stringify(who)})`);
  const bones = model.bones;
  assert(bones.root && bones.head, `${who}: scheletro incompleto`);
  assert(Object.keys(bones).length >= (who === "penny" ? 15 : 28),
    `${who}: troppe poche ossa`);
  value(`window.__model = PennyRig3D.buildModel(${JSON.stringify(who)})`);
  value(`PennyRig3D.applyPose(__model, {time: 0, yaw: 0, action: "idle"})`);
  const idle = value(`JSON.stringify([__model.bones.root.r, __model.bones.root.p, __model.bones.head.r, __model.bones.head.p])`);
  value(`PennyRig3D.applyPose(__model, {time: 800, yaw: 1.1, action: "walk", moving: true, speed: 100})`);
  const walk = value(`JSON.stringify([__model.bones.root.r, __model.bones.root.p, __model.bones.head.r, __model.bones.head.p])`);
  assert(idle !== walk, `${who}: la camminata non muove lo scheletro`);
  if (who === "penny") {
    assert(Math.abs(value("__model.bones.root.r[2]")) < 0.02,
      "Penny non deve coricarsi con la camminata quadrupede");
    assert(Math.abs(value("__model.bones.root.p[1]")) < 0.2,
      "Penny non deve affondare nel piano durante il passo");
  }
  value(`PennyRig3D.applyPose(__model, {time: 1200, yaw: 0.4, lifting: true, action: "held"})`);
  assert(value("__model.lastPose.lift"), `${who}: posa di sollevamento 3D assente`);
  for (const b of Object.values(bones)) {
    for (const n of b.p.concat(b.r, b.ms)) assert(Number.isFinite(n), `${who}: osso non valido`);
  }
}
assert(value("currentLiftSprite()") === "nina_dangle", "posa neutra di sollevamento errata");
value("lifting = true; liftY = 100; liftVelocity = 0; dragTargetLift = 100; dragTilt = -10; liftedAt = performance.now() - 2000");
assert(value("currentLiftSprite()") === "nina_dangle_left", "oscillazione a sinistra errata");
value("dragTilt = 10");
assert(value("currentLiftSprite()") === "nina_dangle_right", "oscillazione a destra errata");
value("dragTilt = 0; heldHappyUntil = 0; liftedAt = performance.now() - 2000");
assert(value("currentLiftPose()") === "dangle", "posa neutra di sollevamento errata");
value("liftY = 100; liftVelocity = 0");
assert(value("currentLiftPose()") === "dangle", "posa sospesa errata");
value("heldHappyUntil = performance.now() + 1000");
assert(value("currentLiftPose()") === "held", "posa in braccio errata");
value("heldHappyUntil = 0; liftY = 10; dragTilt = 0; liftedAt = performance.now() - 100");
assert(value("currentLiftPose()") === "lift", "posa di distacco da terra errata");
value("liftY = 80; liftVelocity = 200; dragTargetLift = 100; liftedAt = performance.now() - 600; dragTilt = 0");
assert(value("currentLiftPose()") === "rise", "posa di risalita errata");
assert(value("currentLiftSprite()") === "nina_rise", "immagine di risalita errata");
value("dragTilt = -10");
assert(value("currentLiftSprite()") === "nina_rise_left", "risalita a sinistra errata");
value("dragTilt = 10");
assert(value("currentLiftSprite()") === "nina_rise_right", "risalita a destra errata");
value("liftY = 20; dragTargetLift = 20; liftVelocity = 100; liftedAt = performance.now() - 250");
assert(value("currentLiftSprite()") === "nina_lift_right", "distacco a destra errato");
value("liftY = 0; dragTargetLift = 0; liftVelocity = 0; dragTilt = 0; liftedAt = performance.now()");
assert(value("currentLiftSprite()") === "nina_grab", "presa iniziale errata");
value("dragTilt = -10; heldHappyUntil = performance.now() + 1000");
assert(value("currentLiftSprite()") === "nina_held_left", "posa in braccio a sinistra errata");
value("dragTilt = 10");
assert(value("currentLiftSprite()") === "nina_held_right", "posa in braccio a destra errata");
value("heldHappyUntil = 0; dragTilt = 0");
value("falling = true; throwVX = 0");
assert(value("currentLiftSprite()") === "nina_fall", "immagine di caduta errata");
value("throwVX = -400");
assert(value("currentLiftSprite()") === "nina_fall_left", "caduta a sinistra errata");
value("throwVX = 400");
assert(value("currentLiftSprite()") === "nina_fall_right", "caduta a destra errata");
value("throwVX = 0; falling = false; lifting = false; liftY = 0; dragTilt = 0");

// Pulisci non deve trasformarsi in sonno appena finisce l'animazione.
value("sleepGuardUntil = performance.now() + 14000; action = 'groom'");
for (let i = 0; i < 30; i++) {
  assert(value("pickAction()") !== "sleep", "Pulisci: il riposo torna subito dopo");
}
// Segui raggiunge il puntatore e produce un salto vero, non solo lo sguardo.
vm.runInContext('switchChar("nina")', sandbox);
fire("pointermove", sandbox, 930, 420);
value("X = 300; homeTarget = null; sleepMode = false");
const followStart = value("X");
value("doAct('follow')");
frames(24, 20000);
assert(value("follow"), "Segui non si attiva");
assert(value("X") > followStart + 40, "Segui non raggiunge il puntatore");
assert(value("followJumpY") > 0 || value("action") === "jump",
       "Segui non fa saltare il pet");
value("doAct('follow')");
assert(!value("follow"), "Segui non si disattiva");

// Nessun suono durante animazioni e trascinamenti: solo hover, e con pausa.
assert(audioInstances === 0, "una registrazione audio è partita da sola");
assert(oscillatorStarts === 0, "la melodia è partita senza passaggio del mouse");
// Un pet che cammina sotto un cursore fermo non deve far partire audio.
value("hoverLast = -1000000; lastPointerMoveAt = -1000000");
fire("pointerenter", pet, 500, 500);
assert(oscillatorStarts === 0, "audio partito senza movimento del mouse");
fire("pointermove", sandbox, 500, 500);
fire("pointerenter", pet, 500, 500);
assert(oscillatorStarts === 3, `melodia hover non avviata (${oscillatorStarts})`);
fire("pointermove", sandbox, 510, 500);
fire("pointerenter", pet, 510, 500);
assert(oscillatorStarts === 3, "la melodia si ripete troppo spesso");

console.log(`web motion ok (${sprites.length} sprite, 3D, sollevamento, audio hover, multi-touch, caduta, fallback, tastiera)`);
