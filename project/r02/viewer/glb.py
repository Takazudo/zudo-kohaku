"""Read and write the small part of binary glTF the site's 3D previews need. Output bytes depend only on the geometry."""

import json
import struct

import numpy as np

COMPONENT = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDTH = {"SCALAR": 1, "VEC3": 3}


def read(path):
    data = path.read_bytes()
    size = struct.unpack("<I", data[12:16])[0]
    return json.loads(data[20:20 + size]), data[28 + size:]


def accessor(doc, blob, index):
    a = doc["accessors"][index]
    view = doc["bufferViews"][a["bufferView"]]
    dtype, width = np.dtype(COMPONENT[a["componentType"]]), WIDTH[a["type"]]
    start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
    stride = view.get("byteStride", dtype.itemsize * width)
    rows = np.ndarray((a["count"], width), dtype, blob, start, (stride, dtype.itemsize))
    return rows.copy()


def matrix(node):
    if "matrix" in node:
        return np.array(node["matrix"], float).reshape(4, 4).T
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    m = np.eye(4)
    m[:3, :3] = np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ]) * np.array(node.get("scale", (1, 1, 1)))
    m[:3, 3] = node.get("translation", (0, 0, 0))
    return m


def triangles(doc, blob, mesh):
    """Every primitive of a mesh as (material index, n x 3 x 3 corner coordinates)."""
    for p in doc["meshes"][mesh]["primitives"]:
        points = accessor(doc, blob, p["attributes"]["POSITION"]).astype(float)
        yield p["material"], points[accessor(doc, blob, p["indices"]).ravel().astype(int)].reshape(-1, 3, 3)


def write(path, parts, materials):
    """parts: (name, material, n x 3 x 3 corners in mm, +Y up). The file is in metres, and viewers derive flat normals."""
    names = list(materials)
    doc = {
        "asset": {"version": "2.0", "generator": "kohaku-r02-viewer"},
        "scene": 0, "scenes": [{"nodes": [0]}],
        "nodes": [{"name": "kohaku-r02", "children": []}],
        "meshes": [], "accessors": [], "bufferViews": [],
        "materials": [{"name": n, "doubleSided": True, **({"alphaMode": "BLEND"} if m[3] < 1 else {}),
                       "pbrMetallicRoughness": {"baseColorFactor": list(m[:4]), "metallicFactor": m[4], "roughnessFactor": m[5]}}
                      for n, m in materials.items()],
    }
    blob = bytearray()

    def add(array, kind, component, target, **extra):
        blob.extend(b"\0" * (-len(blob) % 4))
        doc["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": array.nbytes, "target": target})
        doc["accessors"].append({"bufferView": len(doc["bufferViews"]) - 1, "componentType": component, "count": len(array), "type": kind, **extra})
        blob.extend(array.tobytes())
        return len(doc["accessors"]) - 1

    for name, material, corners in sorted(parts, key=lambda p: (p[0], p[1])):
        # 0.1 um steps: finer differences are only rounding noise of the exporter.
        points, index = np.unique(np.round(corners.reshape(-1, 3) * 1e4).astype(np.int64), axis=0, return_inverse=True)
        faces = index.reshape(-1, 3)
        keep = (faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])
        faces = faces[keep]
        faces = np.array([np.roll(f, -int(np.argmin(f))) for f in faces])
        faces = faces[np.lexsort(faces.T[::-1])]
        xyz = (points / 1e7).astype("<f4")
        wide = len(points) > 65535
        position = add(xyz, "VEC3", 5126, 34962, min=[float(v) for v in xyz.min(0)], max=[float(v) for v in xyz.max(0)])
        indices = add(faces.astype("<u4" if wide else "<u2").reshape(-1, 1), "SCALAR", 5125 if wide else 5123, 34963)
        doc["meshes"].append({"name": name, "primitives": [{"attributes": {"POSITION": position}, "indices": indices, "material": names.index(material)}]})
        doc["nodes"][0]["children"].append(len(doc["nodes"]))
        doc["nodes"].append({"name": name, "mesh": len(doc["meshes"]) - 1})
    doc["buffers"] = [{"byteLength": len(blob)}]
    text = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode()
    text += b" " * (-len(text) % 4)
    blob.extend(b"\0" * (-len(blob) % 4))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(blob)) + struct.pack("<I4s", len(text), b"JSON") + text
                     + struct.pack("<I4s", len(blob), b"BIN\0") + bytes(blob))
