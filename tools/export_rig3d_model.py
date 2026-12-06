#!/usr/bin/env python3
"""Esporta il modello scheletrico condiviso dal motore 3D web.

Il file JSON è una risorsa di runtime: chi installa Penny non ha bisogno di
Node.js. Va rigenerato solo quando cambia la struttura del modello.

Uso: python3 tools/export_rig3d_model.py
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / "penny" / "rig3d.js"
OUT = ROOT / "penny" / "penny" / "rig3d_model.json"

NODE_PROGRAM = r"""
const fs = require('fs'), vm = require('vm');
const ctx = {console};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), ctx);
const out = {};
for (const who of ['nina', 'buddy', 'penny']) {
  const model = ctx.PennyRig3D.buildModel(who);
  const bones = [];
  function walk(b, parent) {
    bones.push({
      name: b.name, parent, p: b.bindP, r: b.bindR,
      shape: b.mesh ? b.mesh.shape : null,
      scale: b.mesh ? b.mesh.scale : null,
      color: b.mesh ? b.mesh.color : null,
      offset: b.mesh ? b.mesh.offset : null,
      texture: b.mesh ? b.mesh.texture : null
    });
    b.children.forEach(c => walk(c, b.name));
  }
  walk(model.root, null);
  out[who] = {kind: model.kind, bones};
}
process.stdout.write(JSON.stringify(out, separators=(',', ':')));
"""

def main() -> None:
    node = shutil.which("node")
    if not node:
        raise SystemExit("Node.js serve solo per rigenerare il modello")
    result = subprocess.run([node, "-e", NODE_PROGRAM, str(JS)],
                            check=True, capture_output=True, text=True)
    data = json.loads(result.stdout)
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    print(f"Modello 3D esportato in {OUT.relative_to(ROOT)}")

if __name__ == "__main__":
    main()
