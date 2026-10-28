"""Limbs — give the wardrobe rig a face and hands.

The wardrobe GLB has twenty-two bones. That is enough to walk, turn, reach and
sit, and not enough to open a jaw, move an eye, lift a brow, part the lips or
curl a finger: the mouth, the eyes and the brows are welded to ``Head`` and
every finger is welded to ``Hand_L``.

This tool fixes the asset instead of faking it in the renderer. The wardrobe
model was generated part by part, and every part is 100% weighted to exactly
one bone, which makes the surgery precise: for a part that should belong to a
new bone, re-point its one joint index at the new bone and give that bone a rest
transform whose inverse bind matrix is chosen so that, at rest, the part sits
exactly where it was. A new bone at pivot *p* with global rest ``T(p)`` and
inverse bind ``T(-p)`` is the identity at rest and a pure rotation about *p*
when it moves. That identity is checked for every vertex, not assumed.

What gets added, and why each pivot is where it is:

* ``Jaw`` — the lower lip rotates about a point near the ear, not about the lip
  itself. The pivot is derived from the head bounding box, a quarter of head
  height up and a fifth back from the mouth.
* ``Eye_L``/``Eye_R`` — the centre of each eyeball. Rotation is gaze; the bone's
  scale is the blink, and the lashes are bound with the eye so they close too.
* ``Brow_L``/``Brow_R``, ``Mouth_L``/``Mouth_R`` — translation-driven, so the
  pivot is only a reference point.
* ``Finger_L_0..3``, ``Thumb_L``, and the right-hand pair — the vertex of each
  digit nearest the palm, which is the knuckle. The fingers have no per-knuckle
  bones, so three joints fold into one bone and the rig reports that limit.

Usage::

    python -m vera_bishop.tools.extend_rig --source in.glb --out out.glb
    python -m vera_bishop.tools.extend_rig --source in.glb --check out.glb
"""
from __future__ import annotations

import argparse
import array
import json
import math
import struct
import sys
from pathlib import Path
from typing import Any

from ..branches.expression.rig import ADDED_BONES, BONE_PARENT, BONE_PARTS, ORIGINAL_BONES

JSON_CHUNK = 0x4E4F534A
BIN_CHUNK = 0x004E4942
COMPONENT = {5121: ("B", 1), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}
VEC_SIZE = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


# --------------------------------------------------------------------- glb i/o
def read_glb(path: Path | str) -> tuple[dict[str, Any], bytearray]:
    data = Path(path).read_bytes()
    magic, version, length = struct.unpack("<III", data[:12])
    if magic != 0x46546C67:
        raise ValueError(f"{path}: not a GLB (magic {magic:#x})")
    if version != 2:
        raise ValueError(f"{path}: GLB version {version}, expected 2")
    offset, document, binary = 12, None, bytearray()
    while offset < length:
        chunk_length, chunk_type = struct.unpack("<II", data[offset:offset + 8])
        payload = data[offset + 8:offset + 8 + chunk_length]
        if chunk_type == JSON_CHUNK:
            document = json.loads(payload.decode("utf-8"))
        elif chunk_type == BIN_CHUNK:
            binary = bytearray(payload)
        offset += 8 + chunk_length
    if document is None:
        raise ValueError(f"{path}: no JSON chunk")
    return document, binary


def write_glb(path: Path | str, document: dict[str, Any], binary: bytearray) -> int:
    text = json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    text += b" " * (-len(text) % 4)
    blob = bytes(binary) + b"\x00" * (-len(binary) % 4)
    total = 12 + 8 + len(text) + 8 + len(blob)
    out = bytearray()
    out += struct.pack("<III", 0x46546C67, 2, total)
    out += struct.pack("<II", len(text), JSON_CHUNK) + text
    out += struct.pack("<II", len(blob), BIN_CHUNK) + blob
    Path(path).write_bytes(out)
    return total


# ------------------------------------------------------------------- matrices
def identity() -> list[float]:
    return [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]


def mat_mul(a: list[float], b: list[float]) -> list[float]:
    """Column-major multiply, the way glTF stores matrices."""
    out = [0.0] * 16
    for col in range(4):
        for row in range(4):
            out[col * 4 + row] = sum(a[k * 4 + row] * b[col * 4 + k] for k in range(4))
    return out


def translation(x: float, y: float, z: float) -> list[float]:
    m = identity()
    m[12], m[13], m[14] = x, y, z
    return m


def quat_matrix(q: list[float]) -> list[float]:
    x, y, z, w = q
    return [
        1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w), 0.0,
        2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w), 0.0,
        2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y), 0.0,
        0.0, 0.0, 0.0, 1.0,
    ]


def trs_matrix(t: list[float], q: list[float], s: list[float]) -> list[float]:
    m = quat_matrix(q)
    for col in range(3):
        for row in range(3):
            m[col * 4 + row] *= s[col]
    m[12], m[13], m[14] = t
    return m


def node_matrix(node: dict[str, Any]) -> list[float]:
    if "matrix" in node:
        return [float(v) for v in node["matrix"]]
    return trs_matrix(
        [float(v) for v in node.get("translation", (0.0, 0.0, 0.0))],
        [float(v) for v in node.get("rotation", (0.0, 0.0, 0.0, 1.0))],
        [float(v) for v in node.get("scale", (1.0, 1.0, 1.0))],
    )


def invert(m: list[float]) -> list[float]:
    """Gauss-Jordan inverse of a 4x4, enough for the rigid transforms here."""
    a = [[m[col * 4 + row] for col in range(4)] + [1.0 if row == col else 0.0 for col in range(4)]
         for row in range(4)]
    for col in range(4):
        pivot = max(range(col, 4), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-12:
            raise ValueError("singular matrix")
        a[col], a[pivot] = a[pivot], a[col]
        scale = a[col][col]
        a[col] = [v / scale for v in a[col]]
        for row in range(4):
            if row == col:
                continue
            factor = a[row][col]
            if factor:
                a[row] = [v - factor * w for v, w in zip(a[row], a[col])]
    out = [0.0] * 16
    for row in range(4):
        for col in range(4):
            out[col * 4 + row] = a[row][4 + col]
    return out


def transform_point(m: list[float], p: tuple[float, float, float]) -> tuple[float, float, float]:
    x, y, z = p
    return (
        m[0] * x + m[4] * y + m[8] * z + m[12],
        m[1] * x + m[5] * y + m[9] * z + m[13],
        m[2] * x + m[6] * y + m[10] * z + m[14],
    )


def matrix_quat(m: list[float]) -> list[float]:
    """Rotation part of a matrix as a quaternion (Shepperd's method)."""
    trace = m[0] + m[5] + m[10]
    if trace > 0:
        s = math.sqrt(trace + 1.0) * 2
        w = 0.25 * s
        x = (m[6] - m[9]) / s
        y = (m[8] - m[2]) / s
        z = (m[1] - m[4]) / s
    elif m[0] > m[5] and m[0] > m[10]:
        s = math.sqrt(1.0 + m[0] - m[5] - m[10]) * 2
        w = (m[6] - m[9]) / s
        x = 0.25 * s
        y = (m[4] + m[1]) / s
        z = (m[8] + m[2]) / s
    elif m[5] > m[10]:
        s = math.sqrt(1.0 + m[5] - m[0] - m[10]) * 2
        w = (m[8] - m[2]) / s
        x = (m[4] + m[1]) / s
        y = 0.25 * s
        z = (m[6] + m[9]) / s
    else:
        s = math.sqrt(1.0 + m[10] - m[0] - m[5]) * 2
        w = (m[1] - m[4]) / s
        x = (m[8] + m[2]) / s
        y = (m[6] + m[9]) / s
        z = 0.25 * s
    length = math.sqrt(x * x + y * y + z * z + w * w) or 1.0
    return [x / length, y / length, z / length, w / length]


# ---------------------------------------------------------------- gltf access
def accessor_data(document: dict[str, Any], binary: bytearray, index: int) -> array.array:
    accessor = document["accessors"][index]
    view = document["bufferViews"][accessor["bufferView"]]
    code, width = COMPONENT[accessor["componentType"]]
    count = accessor["count"] * VEC_SIZE[accessor["type"]]
    start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    return array.array(code, binary[start:start + count * width])


def accessor_offset(document: dict[str, Any], index: int) -> int:
    accessor = document["accessors"][index]
    return document["bufferViews"][accessor["bufferView"]].get("byteOffset", 0) + accessor.get(
        "byteOffset", 0)


def node_index(document: dict[str, Any]) -> dict[str, int]:
    return {node.get("name", f"node_{i}"): i for i, node in enumerate(document["nodes"])}


def parent_map(document: dict[str, Any]) -> dict[int, int]:
    parents: dict[int, int] = {}
    for i, node in enumerate(document["nodes"]):
        for child in node.get("children", ()):
            parents[child] = i
    return parents


def global_matrices(document: dict[str, Any]) -> list[list[float]]:
    parents = parent_map(document)
    cache: dict[int, list[float]] = {}

    def resolve(index: int) -> list[float]:
        if index in cache:
            return cache[index]
        local = node_matrix(document["nodes"][index])
        result = mat_mul(resolve(parents[index]), local) if index in parents else local
        cache[index] = result
        return result

    return [resolve(i) for i in range(len(document["nodes"]))]


def part_vertices(document: dict[str, Any], binary: bytearray, name: str) -> list[tuple[float, float, float]]:
    index = node_index(document).get(name)
    if index is None:
        raise KeyError(f"no mesh node named {name!r}")
    node = document["nodes"][index]
    if "mesh" not in node:
        raise KeyError(f"{name!r} is not a mesh")
    points: list[tuple[float, float, float]] = []
    for primitive in document["meshes"][node["mesh"]]["primitives"]:
        data = accessor_data(document, binary, primitive["attributes"]["POSITION"])
        points.extend((data[i], data[i + 1], data[i + 2]) for i in range(0, len(data), 3))
    return points


def centroid(points: list[tuple[float, float, float]]) -> tuple[float, float, float]:
    n = len(points) or 1
    return (sum(p[0] for p in points) / n, sum(p[1] for p in points) / n, sum(p[2] for p in points) / n)


def bounds(points: list[tuple[float, float, float]]) -> tuple[float, float, float]:
    return (
        max(p[0] for p in points) - min(p[0] for p in points),
        max(p[1] for p in points) - min(p[1] for p in points),
        max(p[2] for p in points) - min(p[2] for p in points),
    )


def closest(points: list[tuple[float, float, float]], target: tuple[float, float, float]) -> tuple[float, float, float]:
    return min(points, key=lambda p: (p[0] - target[0]) ** 2 + (p[1] - target[1]) ** 2
               + (p[2] - target[2]) ** 2)


def pivot_for(bone: str, document: dict[str, Any], binary: bytearray,
              geometry: dict[str, list[tuple[float, float, float]]]) -> tuple[tuple[float, float, float], str]:
    parts = BONE_PARTS[bone]
    if bone == "Jaw":
        mouth = centroid(geometry["mouth_lower"])
        head = bounds(part_vertices(document, binary, "head"))
        # Up a quarter of head height and back a fifth: near the ear, below the eye.
        pivot = (mouth[0], mouth[1] + 0.20 * head[1], mouth[2] + 0.25 * head[2])
        return pivot, "head box 20% back, 25% up from the lower lip"
    if bone.startswith("Eye_"):
        return centroid(geometry[parts[0]]), "eyeball centre"
    if bone.startswith("Finger_") or bone == "Thumb_L" or bone == "Thumb_R":
        side = "L" if bone.endswith("_L") or "_L_" in bone else "R"
        palm = centroid(part_vertices(document, binary, f"{side}_palm"))
        digit = [p for part in parts for p in geometry[part]]
        return closest(digit, palm), "digit vertex nearest the palm centre"
    points = [p for part in parts for p in geometry[part]]
    return centroid(points), "part centroid"


def add_uvs(document: dict[str, Any], binary: bytearray) -> int:
    """Add a planar TEXCOORD_0 so the importer can build tangents.

    The model has no UVs at all. Nothing here is textured, so the coordinates
    are not for sampling — they exist because Godot refuses to generate
    tangents without them, and an import that logs 514 errors is an import
    nobody reads. Planar (x, y) is enough: it has area on every face.
    """
    added = 0
    for mesh in document["meshes"]:
        for primitive in mesh["primitives"]:
            attributes = primitive["attributes"]
            if "TEXCOORD_0" in attributes or "POSITION" not in attributes:
                continue
            positions = accessor_data(document, binary, attributes["POSITION"])
            xs = positions[0::3]
            ys = positions[1::3]
            span_x = (max(xs) - min(xs)) or 1.0
            span_y = (max(ys) - min(ys)) or 1.0
            uvs: list[float] = []
            for vertex in range(len(positions) // 3):
                uvs.append((xs[vertex] - min(xs)) / span_x)
                uvs.append((ys[vertex] - min(ys)) / span_y)
            binary += b"\x00" * (-len(binary) % 4)
            offset = len(binary)
            binary += struct.pack(f"<{len(uvs)}f", *uvs)
            document.setdefault("bufferViews", []).append(
                {"buffer": 0, "byteOffset": offset, "byteLength": len(uvs) * 4})
            document.setdefault("accessors", []).append({
                "bufferView": len(document["bufferViews"]) - 1,
                "componentType": 5126,
                "count": len(positions) // 3,
                "type": "VEC2",
            })
            attributes["TEXCOORD_0"] = len(document["accessors"]) - 1
            added += 1
    return added


def add_normals(document: dict[str, Any], binary: bytearray) -> int:
    """Give every primitive a NORMAL attribute, area-weighted.

    The model ships without normals. Godot will invent them, but it does so
    while generating LODs and warns ``Ignoring face with non-finite normal`` on
    degenerate triangles, which is the kind of asset defect that shows up later
    as a black patch on a cheek. Writing real normals costs 47,000 cross
    products and removes the guesswork.
    """
    added = 0
    for mesh in document["meshes"]:
        for primitive in mesh["primitives"]:
            attributes = primitive["attributes"]
            if "NORMAL" in attributes or "POSITION" not in attributes:
                continue
            positions = accessor_data(document, binary, attributes["POSITION"])
            if "indices" in primitive:
                indices = accessor_data(document, binary, primitive["indices"])
            else:
                indices = array.array("I", range(len(positions) // 3))
            normals = [0.0] * len(positions)
            for i in range(0, len(indices) - 2, 3):
                a, b, c = indices[i], indices[i + 1], indices[i + 2]
                ax, ay, az = (positions[a * 3], positions[a * 3 + 1], positions[a * 3 + 2])
                bx, by, bz = (positions[b * 3], positions[b * 3 + 1], positions[b * 3 + 2])
                cx, cy, cz = (positions[c * 3], positions[c * 3 + 1], positions[c * 3 + 2])
                ux, uy, uz = bx - ax, by - ay, bz - az
                vx, vy, vz = cx - ax, cy - ay, cz - az
                nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
                for vertex in (a, b, c):
                    normals[vertex * 3] += nx
                    normals[vertex * 3 + 1] += ny
                    normals[vertex * 3 + 2] += nz
            for vertex in range(len(positions) // 3):
                nx, ny, nz = (normals[vertex * 3], normals[vertex * 3 + 1],
                              normals[vertex * 3 + 2])
                length = math.sqrt(nx * nx + ny * ny + nz * nz)
                if length < 1e-12:
                    # A degenerate triangle has no normal; up is a better lie
                    # than NaN, which is what the importer does with it.
                    nx, ny, nz = 0.0, 0.0, 1.0
                else:
                    nx, ny, nz = nx / length, ny / length, nz / length
                normals[vertex * 3] = nx
                normals[vertex * 3 + 1] = ny
                normals[vertex * 3 + 2] = nz
            binary += b"\x00" * (-len(binary) % 4)
            offset = len(binary)
            binary += struct.pack(f"<{len(normals)}f", *normals)
            document.setdefault("bufferViews", []).append(
                {"buffer": 0, "byteOffset": offset, "byteLength": len(normals) * 4})
            document.setdefault("accessors", []).append({
                "bufferView": len(document["bufferViews"]) - 1,
                "componentType": 5126,
                "count": len(positions) // 3,
                "type": "VEC3",
            })
            attributes["NORMAL"] = len(document["accessors"]) - 1
            added += 1
    return added


# --------------------------------------------------------------------- surgery
def extend(source: Path | str, out: Path | str) -> dict[str, Any]:
    document, binary = read_glb(source)
    if not document.get("skins"):
        raise ValueError("model has no skin; nothing to extend")
    skin = document["skins"][0]
    names = node_index(document)
    missing = [name for name in ORIGINAL_BONES if name not in names]
    if missing:
        raise ValueError(f"model is missing expected bones: {missing}")

    parents = parent_map(document)
    world = global_matrices(document)
    geometry: dict[str, list[tuple[float, float, float]]] = {}
    for parts in BONE_PARTS.values():
        for part in parts:
            geometry.setdefault(part, part_vertices(document, binary, part))

    base_joint = len(skin["joints"])
    new_indices: dict[str, int] = {}
    joint_slots: dict[str, int] = {}
    bind_inverse: list[float] = []
    precision: dict[str, str] = {}

    for offset, bone in enumerate(ADDED_BONES):
        if bone in names:
            raise ValueError(f"{bone!r} already exists; model already extended")
        pivot, reason = pivot_for(bone, document, binary, geometry)
        precision[bone] = reason
        parent = names[BONE_PARENT[bone]]
        desired = translation(*pivot)  # identity rotation: local axes are model axes
        local = mat_mul(invert(world[parent]), desired)
        node = {
            "name": bone,
            "translation": [round(v, 6) for v in (local[12], local[13], local[14])],
            "rotation": [round(v, 7) for v in matrix_quat(local)],
            "scale": [1.0, 1.0, 1.0],
        }
        index = len(document["nodes"])
        document["nodes"].append(node)
        document["nodes"][parent].setdefault("children", []).append(index)
        new_indices[bone] = index
        joint_slots[bone] = base_joint + offset
        world.append(desired)
        skin["joints"].append(index)
        bind_inverse.extend(invert(desired))
        names[bone] = index

    # One inverse bind matrix per joint, in joint order: the 22 the model already
    # has, then the 17 new ones. A skin whose matrix count differs from its joint
    # count is invalid glTF, so the whole block is rebuilt, not appended to.
    if "inverseBindMatrices" in skin:
        existing = list(accessor_data(document, binary, skin["inverseBindMatrices"]))
        expected = base_joint * 16
        if len(existing) != expected:
            raise ValueError(f"skin has {len(existing) // 16} inverse bind matrices "
                             f"for {base_joint} joints")
    else:
        existing = [identity()[i] for _ in range(base_joint) for i in range(16)]
    full_bind = existing + bind_inverse
    binary += b"\x00" * (-len(binary) % 4)
    offset = len(binary)
    binary += struct.pack(f"<{len(full_bind)}f", *full_bind)
    document.setdefault("bufferViews", []).append(
        {"buffer": 0, "byteOffset": offset, "byteLength": len(full_bind) * 4})
    document.setdefault("accessors", []).append({
        "bufferView": len(document["bufferViews"]) - 1,
        "componentType": 5126,
        "count": len(skin["joints"]),
        "type": "MAT4",
    })
    skin["inverseBindMatrices"] = len(document["accessors"]) - 1

    # Re-point each part's single joint at its new bone, with weight 1.
    rebound: list[str] = []
    for bone, parts in BONE_PARTS.items():
        joint = joint_slots[bone]
        for part in parts:
            index = names[part]
            for primitive in document["meshes"][document["nodes"][index]["mesh"]]["primitives"]:
                attributes = primitive["attributes"]
                joint_accessor = document["accessors"][attributes["JOINTS_0"]]
                weight_accessor = document["accessors"][attributes["WEIGHTS_0"]]
                if joint_accessor["componentType"] != 5121:
                    raise ValueError(f"{part}: unexpected joint component type "
                                     f"{joint_accessor['componentType']}")
                if joint_accessor["count"] != weight_accessor["count"]:
                    raise ValueError(f"{part}: joint and weight counts differ")
                start = accessor_offset(document, attributes["JOINTS_0"])
                for vertex in range(joint_accessor["count"]):
                    binary[start + vertex * 4:start + vertex * 4 + 4] = bytes((joint, 0, 0, 0))
                start = accessor_offset(document, attributes["WEIGHTS_0"])
                packed = struct.pack("<4f", 1.0, 0.0, 0.0, 0.0)
                for vertex in range(weight_accessor["count"]):
                    binary[start + vertex * 16:start + vertex * 16 + 16] = packed
                rebound.append(part)

    normals = add_normals(document, binary)
    uvs = add_uvs(document, binary)
    document["buffers"][0]["byteLength"] = len(binary)
    size = write_glb(out, document, binary)
    return {
        "source": str(source),
        "out": str(out),
        "bytes": size,
        "bones_before": base_joint,
        "bones_after": len(skin["joints"]),
        "added": list(ADDED_BONES),
        "parts_rebound": len(rebound),
        "normals_added": normals,
        "uvs_added": uvs,
        "pivots": precision,
    }


# -------------------------------------------------------------- verification
def check(source: Path | str, out: Path | str) -> dict[str, Any]:
    """Prove the surgery: same rest pose, one new bone per part, and it moves."""
    before_doc, before_bin = read_glb(source)
    after_doc, after_bin = read_glb(out)
    before_names = node_index(before_doc)
    after_names = node_index(after_doc)
    skin_before = before_doc["skins"][0]
    skin_after = after_doc["skins"][0]

    problems: list[str] = []
    if len(skin_after["joints"]) != len(skin_before["joints"]) + len(ADDED_BONES):
        problems.append(f"joint count {len(skin_after['joints'])}, expected "
                        f"{len(skin_before['joints']) + len(ADDED_BONES)}")
    for bone in ADDED_BONES:
        if bone not in after_names:
            problems.append(f"missing bone {bone}")
    for bone in ORIGINAL_BONES:
        if bone not in after_names:
            problems.append(f"lost bone {bone}")

    world = global_matrices(after_doc)
    inverse_bind = accessor_data(after_doc, after_bin, skin_after["inverseBindMatrices"])
    max_error = 0.0
    tested = 0
    moved: dict[str, float] = {}

    for bone, parts in BONE_PARTS.items():
        joint_slot = skin_after["joints"].index(after_names[bone])
        ibm = list(inverse_bind[joint_slot * 16:(joint_slot + 1) * 16])
        rest = mat_mul(world[after_names[bone]], ibm)
        # A 20-degree test rotation about the bone's own x axis.
        angle = math.radians(20.0)
        rotation = [
            1.0, 0.0, 0.0, 0.0,
            0.0, math.cos(angle), math.sin(angle), 0.0,
            0.0, -math.sin(angle), math.cos(angle), 0.0,
            0.0, 0.0, 0.0, 1.0,
        ]
        posed = mat_mul(mat_mul(world[after_names[bone]], rotation), ibm)
        for part in parts:
            index = after_names[part]
            node = after_doc["nodes"][index]
            for primitive in after_doc["meshes"][node["mesh"]]["primitives"]:
                joints = accessor_data(after_doc, after_bin, primitive["attributes"]["JOINTS_0"])
                weights = accessor_data(after_doc, after_bin, primitive["attributes"]["WEIGHTS_0"])
                positions = accessor_data(after_doc, after_bin, primitive["attributes"]["POSITION"])
                original = part_vertices(before_doc, before_bin, part)
                for vertex in range(len(positions) // 3):
                    if joints[vertex * 4] != joint_slot:
                        problems.append(f"{part}: vertex {vertex} bound to joint {joints[vertex * 4]}")
                        break
                    if abs(weights[vertex * 4] - 1.0) > 1e-5:
                        problems.append(f"{part}: vertex {vertex} weight {weights[vertex * 4]}")
                        break
                    point = (positions[vertex * 3], positions[vertex * 3 + 1], positions[vertex * 3 + 2])
                    rest_point = transform_point(rest, point)
                    error = max(abs(a - b) for a, b in zip(rest_point, original[vertex]))
                    max_error = max(max_error, error)
                    tested += 1
                    if part == parts[0]:
                        posed_point = transform_point(posed, point)
                        moved[bone] = max(moved.get(bone, 0.0), max(
                            abs(a - b) for a, b in zip(posed_point, rest_point)))
    if max_error > 1e-4:
        problems.append(f"bind pose moved: max error {max_error:.6f} m")
    for bone, distance in moved.items():
        if distance <= 0.0:
            problems.append(f"{bone}: a 20 degree rotation moved nothing")

    # The jaw must move the lower lip and leave the upper lip alone.
    separation = _jaw_isolation(after_doc, after_bin, after_names)
    if separation is not None and separation >= -1e-4:
        problems.append(f"jaw rotation moves the upper lip too ({separation:.4f} m)")

    return {
        "ok": not problems,
        "problems": problems,
        "vertices_checked": tested,
        "max_bind_error_m": round(max_error, 9),
        "added_bones": len(ADDED_BONES),
        "bones": len(skin_after["joints"]),
        "jaw_isolation_m": None if separation is None else round(separation, 5),
        "moves": {bone: round(distance, 5) for bone, distance in sorted(moved.items())},
    }


def _jaw_isolation(document: dict[str, Any], binary: bytearray, names: dict[str, int]) -> float | None:
    """After a jaw rotation, upper-lip travel minus lower-lip travel: negative is right."""
    if "Jaw" not in names:
        return None
    skin = document["skins"][0]
    slot = skin["joints"].index(names["Jaw"])
    ibm = accessor_data(document, binary, skin["inverseBindMatrices"])
    world = global_matrices(document)
    angle = math.radians(20.0)
    rotation = [1.0, 0, 0, 0, 0, math.cos(angle), math.sin(angle), 0, 0, -math.sin(angle),
                math.cos(angle), 0, 0, 0, 0, 1.0]
    def travel(part: str) -> float:
        """How far a part moves when the jaw opens, given the bone it actually owns."""
        node = document["nodes"][names[part]]
        best = 0.0
        for primitive in document["meshes"][node["mesh"]]["primitives"]:
            joints = accessor_data(document, binary, primitive["attributes"]["JOINTS_0"])
            slot = joints[0]
            bone_node = skin["joints"][slot]
            bind = list(ibm[slot * 16:(slot + 1) * 16])
            posed = world[bone_node]
            if bone_node == names["Jaw"]:
                posed = mat_mul(posed, rotation)
            skin_matrix = mat_mul(posed, bind)
            data = accessor_data(document, binary, primitive["attributes"]["POSITION"])
            for i in range(0, len(data), 3):
                point = (data[i], data[i + 1], data[i + 2])
                a = transform_point(identity(), point)
                b = transform_point(skin_matrix, point)
                best = max(best, max(abs(x - y) for x, y in zip(a, b)))
        return best

    return travel("mouth_upper_1") - travel("mouth_lower")


# ------------------------------------------------------------------------ cli
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Add face and finger bones to the wardrobe rig.")
    parser.add_argument("--source", required=True, help="the original wardrobe GLB")
    parser.add_argument("--out", help="where to write the extended GLB")
    parser.add_argument("--check", help="verify an already-extended GLB against the source")
    parser.add_argument("--json", action="store_true", help="print the full report")
    args = parser.parse_args(argv)

    if args.check:
        report = check(args.source, args.check)
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            print(f"bind error {report['max_bind_error_m']:.2e} m over "
                  f"{report['vertices_checked']} vertices, {report['bones']} bones")
            print(f"jaw isolation {report['jaw_isolation_m']} m "
                  f"(negative = upper lip still, lower lip moving)")
            print("OK" if report["ok"] else "FAILED: " + "; ".join(report["problems"]))
        return 0 if report["ok"] else 1

    if not args.out:
        parser.error("--out is required unless --check is used")
    report = extend(args.source, args.out)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"added {len(report['added'])} bones: {report['bones_before']} -> "
              f"{report['bones_after']}, {report['parts_rebound']} parts re-bound, "
              f"{report['normals_added']} normals + {report['uvs_added']} UV sets added")
        for bone, reason in report["pivots"].items():
            print(f"  {bone:12s} {reason}")
        print(f"wrote {report['out']} ({report['bytes'] / 1e6:.2f} MB)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
