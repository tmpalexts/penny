#!/usr/bin/env python3
"""Converte i modelli GLB forniti per Nina e Buddy in asset P3D.

I due file allegati contengono mesh, materiali e un rig con 21 clip.  Qui
la geometria non viene ridisegnata né texturizzata con le vecchie tavole:
le pose vengono campionate direttamente dalle clip e conservano i colori
dei materiali originali.  Ogni stato pubblica una mesh 3D autonoma, così
funzionano sia l'app desktop sia il renderer web senza dipendenze glTF.

Uso:
    python3 tools/import_gltf_assets.py
    python3 tools/import_gltf_assets.py --check
"""

from __future__ import annotations

import argparse
import json
import math
import struct
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "penny" / "penny" / "characters" / "assets"
OUT = ASSETS / "models3d"
MODELS = ROOT / "assets_src" / "models"
WHITE_TEXTURE = "p3d_white"

COMPONENT = {
    5120: "i1",
    5121: "u1",
    5122: "<i2",
    5123: "<u2",
    5125: "<u4",
    5126: "<f4",
}
COUNT = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

# Le clip sono dell'autore dei GLB.  Per gli stati statici si sceglie un
# fotogramma rappresentativo; la camminata usa tre punti dello stesso ciclo.
STATE_CLIPS = {
    "base": ("Idle", 0.35),
    # I GLB non hanno shape key o una clip di blink: la palpebra viene
    # modellata sulle primitive degli occhi mantenendo la stessa testa.
    "blink": ("Idle", 0.35),
    "happy": ("Happy_bozza", 1.0),
    "sad": ("Sad_bozza", 1.0),
    "thinking": ("Shrug_bozza", 1.0),
    "sleep": ("Sleep_bozza", 1.0),
    "walk1": ("Walk", 0.12),
    "walk2": ("Walk", 0.48),
    "walk3": ("Walk", 0.84),
    "groom": ("Sniff_bozza", 1.0),
    "rear": ("Jump_bozza", 0.55),
    "play": ("Bow_bozza", 1.0),
    "dangle": ("Rescue", 0.45),
    "angry": ("Angry_bozza", 1.0),
    "laugh": ("Celebrate_bozza", 0.75),
    "dance": ("Dance_bozza", 0.75),
    "belly": ("Crawl_bozza", 1.0),
}


class GLB:
    """Lettore minimo dei GLB con skin e animazioni (senza servizi esterni)."""

    def __init__(self, path: Path):
        raw = path.read_bytes()
        magic, _version, _total = struct.unpack_from("<III", raw, 0)
        if magic != 0x46546C67:
            raise ValueError(f"{path}: non è un GLB")
        offset = 12
        self.json = None
        self.bin = b""
        while offset < len(raw):
            size, kind = struct.unpack_from("<II", raw, offset)
            offset += 8
            data = raw[offset : offset + size]
            offset += size
            if kind == 0x4E4F534A:
                self.json = json.loads(data)
            elif kind == 0x4E4942:
                self.bin = data
        if self.json is None:
            raise ValueError(f"{path}: chunk JSON mancante")
        self.nodes = self.json["nodes"]
        self.parents = {}
        for index, node in enumerate(self.nodes):
            for child in node.get("children", []):
                self.parents[child] = index
        skin = self.json["skins"][0]
        self.joints = skin["joints"]
        self.ibm = self.accessor(skin["inverseBindMatrices"]).reshape(-1, 4, 4)
        self.clips = {clip["name"]: clip for clip in self.json.get("animations", [])}

    def accessor(self, index: int) -> np.ndarray:
        spec = self.json["accessors"][index]
        view = self.json["bufferViews"][spec["bufferView"]]
        dtype = np.dtype(COMPONENT[spec["componentType"]])
        width = COUNT[spec["type"]]
        start = view.get("byteOffset", 0) + spec.get("byteOffset", 0)
        count = spec["count"]
        stride = view.get("byteStride", 0)
        if stride and stride != dtype.itemsize * width:
            out = np.empty((count, width), dtype=dtype)
            for row in range(count):
                out[row] = np.frombuffer(self.bin, dtype, width, start + row * stride)
        else:
            out = np.frombuffer(self.bin, dtype, count * width, start).reshape(count, width).copy()
        if spec.get("normalized"):
            if np.issubdtype(out.dtype, np.unsignedinteger):
                out = out.astype(np.float32) / np.iinfo(out.dtype).max
            elif np.issubdtype(out.dtype, np.signedinteger):
                out = out.astype(np.float32) / max(1, np.iinfo(out.dtype).max)
        return out

    @staticmethod
    def quat_matrix(q) -> np.ndarray:
        x, y, z, w = (float(v) for v in q)
        norm = x * x + y * y + z * z + w * w
        if norm < 1e-12:
            return np.eye(3)
        scale = 2.0 / norm
        xx, yy, zz = x * x * scale, y * y * scale, z * z * scale
        xy, xz, yz = x * y * scale, x * z * scale, y * z * scale
        wx, wy, wz = w * x * scale, w * y * scale, w * z * scale
        return np.array(
            [
                [1 - yy - zz, xy - wz, xz + wy],
                [xy + wz, 1 - xx - zz, yz - wx],
                [xz - wy, yz + wx, 1 - xx - yy],
            ],
            dtype=float,
        )

    @staticmethod
    def compose(translation, rotation, scale) -> np.ndarray:
        matrix = np.eye(4)
        matrix[:3, :3] = GLB.quat_matrix(rotation) @ np.diag(scale)
        matrix[:3, 3] = translation
        return matrix

    def local(self, index: int, overrides=None) -> np.ndarray:
        node = self.nodes[index]
        if overrides and index in overrides:
            translation, rotation, scale = overrides[index]
        else:
            translation = node.get("translation", [0, 0, 0])
            rotation = node.get("rotation", [0, 0, 0, 1])
            scale = node.get("scale", [1, 1, 1])
        return self.compose(
            np.asarray(translation, dtype=float),
            np.asarray(rotation, dtype=float),
            np.asarray(scale, dtype=float),
        )

    def sample(self, clip: dict, time_value: float) -> dict:
        overrides = {}
        for channel in clip["channels"]:
            target = channel["target"]
            node_index = target["node"]
            path = target["path"]
            sampler = clip["samplers"][channel["sampler"]]
            times = self.accessor(sampler["input"]).ravel()
            values = self.accessor(sampler["output"])
            if time_value <= times[0]:
                value = values[0]
            elif time_value >= times[-1]:
                value = values[-1]
            else:
                index = int(np.searchsorted(times, time_value, side="right") - 1)
                if sampler.get("interpolation") == "STEP":
                    value = values[index]
                else:
                    fraction = (time_value - times[index]) / (times[index + 1] - times[index])
                    if path == "rotation":
                        first = values[index].astype(float)
                        second = values[index + 1].astype(float)
                        if np.dot(first, second) < 0:
                            second = -second
                        value = first * (1 - fraction) + second * fraction
                        value = value / max(1e-12, np.linalg.norm(value))
                    else:
                        value = values[index] * (1 - fraction) + values[index + 1] * fraction
            node = self.nodes[node_index]
            current = overrides.get(
                node_index,
                [
                    node.get("translation", [0, 0, 0]),
                    node.get("rotation", [0, 0, 0, 1]),
                    node.get("scale", [1, 1, 1]),
                ],
            )
            current = [list(item) for item in current]
            if path == "translation":
                current[0] = value
            elif path == "rotation":
                current[1] = value
            elif path == "scale":
                current[2] = value
            overrides[node_index] = current
        return overrides

    def skin_matrices(self, clip: dict, time_value: float) -> np.ndarray:
        overrides = self.sample(clip, time_value)
        globals_ = {}

        def visit(index, parent):
            world = parent @ self.local(index, overrides)
            globals_[index] = world
            for child in self.nodes[index].get("children", []):
                visit(child, world)

        for root in self.json["scenes"][self.json.get("scene", 0)]["nodes"]:
            visit(root, np.eye(4))
        matrices = []
        for joint, inverse_bind in zip(self.joints, self.ibm):
            # glTF memorizza le matrici in column-major.
            matrices.append(globals_[joint] @ inverse_bind.reshape(4, 4).T)
        return np.asarray(matrices)


def linear_to_srgb(color) -> np.ndarray:
    values = np.asarray(color[:3], dtype=float)
    return np.where(
        values <= 0.0031308,
        values * 12.92,
        1.055 * np.power(np.maximum(values, 0), 1 / 2.4) - 0.055,
    )


def material_color(material: dict) -> np.ndarray:
    pbr = material.get("pbrMetallicRoughness", {})
    factor = pbr.get("baseColorFactor")
    if factor is None:
        return np.ones(3, dtype=np.float32)
    return np.clip(linear_to_srgb(factor), 0, 1).astype(np.float32)


def rotation_y(angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=float)


def extract_mesh(glb: GLB, clip: dict, time_value: float, blink: bool = False) -> dict:
    matrices = glb.skin_matrices(clip, time_value)
    parts = []
    for primitive in glb.json["meshes"][0]["primitives"]:
        material = glb.json["materials"][primitive.get("material", 0)]
        # Il salvagente/anello è un accessorio della demo allegata, non
        # parte del corpo del pet.
        if "Buoy" in str(material.get("name", "")):
            continue
        attrs = primitive["attributes"]
        pos = glb.accessor(attrs["POSITION"]).astype(float)
        norm = glb.accessor(attrs["NORMAL"]).astype(float)
        weights = glb.accessor(attrs["WEIGHTS_0"]).astype(float)
        joints = glb.accessor(attrs["JOINTS_0"]).astype(int)
        skinned_p = np.zeros_like(pos)
        skinned_n = np.zeros_like(norm)
        for slot in range(4):
            weight = weights[:, slot : slot + 1]
            matrix = matrices[joints[:, slot]]
            skinned_p += weight * (
                np.einsum("nij,nj->ni", matrix[:, :3, :3], pos) + matrix[:, :3, 3]
            )
            skinned_n += weight * np.einsum("nij,nj->ni", matrix[:, :3, :3], norm)
        indices = (
            glb.accessor(primitive["indices"]).astype(int).ravel()
            if "indices" in primitive
            else np.arange(len(pos), dtype=int)
        )
        parts.append(
            {
                "material": material,
                "positions": skinned_p,
                "normals": skinned_n,
                "indices": indices,
            }
        )

    eye_centers = {}
    eye_midpoint = 0.0
    if blink:
        eye_parts = [
            part
            for part in parts
            if any(
                token in str(part["material"].get("name", ""))
                for token in ("_Iris", "_Pupil", "_Highlight")
            )
        ]
        eye_vertices = np.concatenate([part["positions"] for part in eye_parts], axis=0)
        eye_midpoint = float(np.median(eye_vertices[:, 0]))
        midpoint = eye_midpoint
        for side in (-1, 1):
            selected = eye_vertices[
                (eye_vertices[:, 0] < midpoint) if side < 0 else (eye_vertices[:, 0] >= midpoint)
            ]
            eye_centers[side] = np.median(selected, axis=0)

    positions = []
    normals = []
    colors = []
    faces = []
    offset = 0
    for part in parts:
        material = part["material"]
        name = str(material.get("name", ""))
        skinned_p = part["positions"]
        indices = part["indices"]
        color = material_color(material)
        if blink and any(token in name for token in ("_Iris", "_Pupil", "_Highlight")):
            # La palpebra è una sottile striscia scura; le primitive
            # restano chiuse e non vengono cancellate, così non si aprono
            # buchi nella testa.
            skinned_p = skinned_p.copy()
            for side in (-1, 1):
                selected = (
                    skinned_p[:, 0] < eye_midpoint if side < 0 else skinned_p[:, 0] >= eye_midpoint
                )
                if not np.any(selected):
                    continue
                center = eye_centers[side]
                delta = skinned_p[selected, 1] - center[1]
                # Schiacciamo la palpebra senza collassarla su due piani:
                # conservare una minima curvatura evita normali nulle sul
                # bordo e mantiene una striscia scura leggibile.
                skinned_p[selected, 1] = center[1] + delta * 0.08
            color = np.asarray([0.018, 0.012, 0.010], dtype=np.float32)
        # La pelliccia dei GLB contiene 96 triangoli degeneri e una
        # cucitura aperta.  Si saldano i vertici, si eliminano i triangoli a
        # area nulla e si richiudono soltanto quei bordi: la pelle resta
        # quella fornita, senza buchi o facce invisibili.
        surface = trimesh.Trimesh(vertices=skinned_p, faces=indices.reshape(-1, 3), process=True)
        surface.update_faces(surface.nondegenerate_faces())
        trimesh.repair.fill_holes(surface)
        trimesh.repair.fix_normals(surface)
        # I vertici rimasti senza triangoli dopo la pulizia non devono
        # finire nel P3D: avrebbero normale nulla e sporcherebbero gli
        # strumenti di validazione pur non essendo disegnati.
        surface.remove_unreferenced_vertices()
        if not surface.is_watertight:
            raise RuntimeError(f"{name or 'mesh'}: superficie non chiusa")
        positions.append(np.asarray(surface.vertices, dtype=float))
        normals.append(np.asarray(surface.vertex_normals, dtype=float))
        colors.append(np.repeat(color[None, :], len(surface.vertices), axis=0))
        faces.append(np.asarray(surface.faces, dtype=int) + offset)
        offset += len(surface.vertices)
    return {
        "positions": np.concatenate(positions),
        "normals": np.concatenate(normals),
        "colors": np.concatenate(colors),
        "faces": np.concatenate(faces),
    }


def write_p3d(path: Path, header: dict, arrays: list[np.ndarray]) -> None:
    raw_header = json.dumps(header, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    raw_header += b" " * ((4 - ((4 + len(raw_header)) % 4)) % 4)
    with path.open("wb") as handle:
        handle.write(b"P3D1")
        handle.write(struct.pack("<I", len(raw_header)))
        handle.write(raw_header)
        for array in arrays:
            handle.write(np.ascontiguousarray(array).tobytes())


def ensure_white_texture() -> None:
    path = OUT / f"{WHITE_TEXTURE}.png"
    Image.new("RGBA", (4, 4), (255, 255, 255, 255)).save(path)


def build_character(who: str, states: dict, out: Path = OUT) -> list[dict]:
    source = MODELS / f"{who.capitalize()}_corpo_coda.glb"
    glb = GLB(source)
    base_clip_name, base_time = STATE_CLIPS["base"]
    base = extract_mesh(glb, glb.clips[f"{source.stem.split('_')[0]}_{base_clip_name}"], base_time)
    axis = rotation_y(math.pi / 2)  # il muso dei GLB guarda +Z: Penny guarda +X
    base_p = base["positions"] @ axis.T
    min_y = float(base_p[:, 1].min())
    height = max(1e-5, float(base_p[:, 1].max() - min_y))
    target_height = 2.8
    scale = target_height / height
    center = np.array(
        [
            (base_p[:, 0].min() + base_p[:, 0].max()) * 0.5,
            min_y,
            (base_p[:, 2].min() + base_p[:, 2].max()) * 0.5,
        ]
    )
    headers = []
    out.mkdir(parents=True, exist_ok=True)
    ensure_white_texture()
    prefix = source.stem.split("_")[0]
    state_specs = dict(states)
    state_specs.setdefault("blink", {"ref": {"time": 4190, "yaw": 0.0, "action": "idle"}})
    for state_name, clip_spec in STATE_CLIPS.items():
        if state_name not in state_specs:
            continue
        clip_name, time_value = clip_spec
        full_clip = f"{prefix}_{clip_name}"
        mesh = extract_mesh(
            glb,
            glb.clips[full_clip],
            time_value,
            blink=state_name == "blink",
        )
        points = (mesh["positions"] @ axis.T - center) * scale
        normals = mesh["normals"] @ axis.T
        lengths = np.linalg.norm(normals, axis=1, keepdims=True)
        normals /= np.maximum(lengths, 1e-9)
        vertices = points.astype("<f4")
        count = len(vertices)
        if count > 65535:
            raise RuntimeError(f"{who}/{state_name}: troppi vertici per P3D")
        faces = mesh["faces"].astype(np.int32)
        header = {
            "version": 2,
            "who": who,
            "state": state_name,
            "source": f"{who}_{state_name}",
            "source_model": str(source.relative_to(ROOT)),
            "source_clip": full_clip,
            "source_time": time_value,
            "front_texture": WHITE_TEXTURE,
            "back_texture": WHITE_TEXTURE,
            "blink_texture": None,
            "reference": state_specs[state_name]["ref"],
            "bones": ["hips"],
            "vertices": count,
            "front_triangles": len(faces),
            "back_triangles": 0,
            "source_size": [340, 340],
            "world_scale": target_height / 340.0,
            "kind": "continuous_plush_mesh",
            "geometry": "provided_gltf_rig",
            "material": "vertex_colors",
            "vertex_colors": True,
            "source_image": False,
            "projection": "provided_gltf",
            "static_pose": True,
            "watertight": True,
            "orthographic_uvs": True,
        }
        uv = np.zeros((count, 2), dtype="<f4")
        bone_indices = np.zeros((count, 4), dtype=np.uint8)
        bone_weights = np.zeros((count, 4), dtype=np.uint8)
        bone_weights[:, 0] = 255
        write_p3d(
            out / f"{who}_{state_name}.p3d",
            header,
            [
                vertices,
                normals.astype("<f4"),
                uv,
                bone_indices,
                bone_weights,
                faces.astype("<u2").ravel(),
                np.zeros(0, dtype="<u2"),
                mesh["colors"].astype("<f4"),
                uv,
            ],
        )
        headers.append(header)
        print(
            f"  {who}/{state_name}: {count} vertici, {len(faces)} triangoli, "
            f"clip {full_clip}@{time_value:g}s"
        )
    return headers


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="verifica soltanto gli asset importati"
    )
    args = parser.parse_args()
    from build_3d_assets import STATES

    if args.check:
        missing = [
            f"{who}_{state}"
            for who in ("nina", "buddy")
            for state in STATE_CLIPS
            if not (OUT / f"{who}_{state}.p3d").exists()
        ]
        if missing:
            print("Asset glTF mancanti:", ", ".join(missing))
            return 1
        print("Asset glTF presenti")
        return 0
    for who in ("nina", "buddy"):
        print(f"Importazione modello {who}…")
        build_character(who, STATES)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
