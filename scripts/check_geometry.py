"""Geometry sanity checks on the built scene.

Flags: objects floating above / sunk below their support, unwanted intersections (furniture in
walls, trees through the roof, furniture overlapping furniture), openings that don't cut through
their wall, doors that can't swing 90°, inverted normals on closed meshes, furniture outside its
room, and a wall-section comparison against the spec (z = 1.0 m) with an overlay image.

usage: python scripts/check_geometry.py [--blend scene/house.blend] [--out renders/checks/phaseN]
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
import bmesh  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402

import spec_lib as S  # noqa: E402

SUPPORT_KINDS = {
    "floor": {"slab", "rug"},
    "ground": {"ground", "surface", "bed_soil"},
    "furniture": {"furniture", "built_in", "slab", "rug"},
    "wall": {"wall"},
}
FURN = {"furniture", "built_in", "decor", "lamp"}


class Item:
    def __init__(self, name, props, verts, polys):
        self.name = name
        self.kind = props.get("hv_kind", "")
        self.support = props.get("hv_support")
        self.room = props.get("hv_room")
        self.allow = set(filter(None, str(props.get("hv_allow", "")).split(",")))
        self.props = props
        self.verts = verts
        self.polys = polys
        a = np.array([tuple(v) for v in verts]) if verts else np.zeros((1, 3))
        self.lo, self.hi = a.min(0), a.max(0)
        self._bvh = None
        self._bvh_shrunk = None

    def bvh(self, shrink=0.0):
        if shrink <= 0:
            if self._bvh is None:
                self._bvh = BVHTree.FromPolygons(self.verts, self.polys, epsilon=0.0)
            return self._bvh
        if self._bvh_shrunk is None:
            c = Vector(((self.lo + self.hi) / 2).tolist())
            vs = []
            for v in self.verts:
                d = v - c
                vs.append(Vector((v.x - math.copysign(min(shrink, abs(d.x)), d.x),
                                  v.y - math.copysign(min(shrink, abs(d.y)), d.y),
                                  v.z - math.copysign(min(shrink, abs(d.z)), d.z))))
            self._bvh_shrunk = BVHTree.FromPolygons(vs, self.polys, epsilon=0.0)
        return self._bvh_shrunk


def collect():
    dg = bpy.context.evaluated_depsgraph_get()
    items = []
    counts = {}
    for inst in dg.object_instances:
        ob = inst.object
        if ob.type != "MESH":
            continue
        src = inst.instance_object if inst.is_instance else ob
        if inst.is_instance:
            props = dict(inst.parent.original.items()) if inst.parent else {}
            props.update({k: v for k, v in src.original.items() if k not in props})
            base = inst.parent.original.name if inst.parent else src.name
            counts[base] = counts.get(base, 0) + 1
            name = f"{base}#{counts[base]}"
        else:
            props = dict(ob.original.items())
            name = ob.original.name
            if ob.original.hide_render:
                continue
        me = ob.to_mesh() if not inst.is_instance else src.data
        mw = inst.matrix_world.copy()
        verts = [mw @ v.co for v in me.vertices]
        polys = [tuple(p.vertices) for p in me.polygons]
        if not inst.is_instance:
            ob.to_mesh_clear()
        if polys:
            items.append(Item(name, props, verts, polys))
    return items


def ray_all(bvh, origin, direction, maxd):
    hits = []
    o = Vector(origin)
    d = Vector(direction).normalized()
    travelled = 0.0
    while travelled < maxd:
        loc, nrm, idx, dist = bvh.ray_cast(o, d, maxd - travelled)
        if loc is None:
            break
        hits.append(travelled + dist)
        travelled += dist + 1e-4
        o = loc + d * 1e-4
    return hits


def _first_upward_hit(bvh, start, maxd):
    """First upward-facing surface below `start`. Hits on downward-facing faces are skipped: they
    mean the probe started inside a closed mesh (e.g. under a table top with little clearance)."""
    o = Vector(start)
    d = Vector((0, 0, -1))
    left = maxd
    while left > 0:
        loc, nrm, _, dist = bvh.ray_cast(o, d, left)
        if loc is None:
            return None
        if nrm.z > 0.1:
            return loc
        left -= dist + 1e-4
        o = loc + d * 1e-4
    return None


# ---------------------------------------------------------------------------------------------
def check_support(items, rep):
    by_kind = {}
    for it in items:
        by_kind.setdefault(it.kind, []).append(it)
    n = 0
    for it in items:
        if not it.support or it.support not in SUPPORT_KINDS:
            continue
        cands = [s for s in items if s.kind in SUPPORT_KINDS[it.support] and s is not it]
        if it.support == "furniture":
            cands = [s for s in cands if s.name != it.name]
        cx, cy = (it.lo[0] + it.hi[0]) / 2, (it.lo[1] + it.hi[1]) / 2
        # probe the footprint centre plus 4 inset points; keep the highest support below
        pts = [(cx, cy)]
        dx, dy = (it.hi[0] - it.lo[0]) * 0.3, (it.hi[1] - it.lo[1]) * 0.3
        pts += [(cx - dx, cy - dy), (cx + dx, cy - dy), (cx - dx, cy + dy), (cx + dx, cy + dy)]
        best = None
        for (px, py) in pts:
            start = Vector((px, py, it.lo[2] + 0.25))
            for s in cands:
                if not (s.lo[0] - 0.01 <= px <= s.hi[0] + 0.01 and s.lo[1] - 0.01 <= py <= s.hi[1] + 0.01):
                    continue
                loc = _first_upward_hit(s.bvh(), start, 3.0)
                if loc is not None and (best is None or loc.z > best[0]):
                    best = (loc.z, s.name)
        tol_sunk = float(it.props.get("hv_sink_ok", 0.03))
        if best is None:
            rep.append(f"SUPPORT  {it.name}: nothing of kind {sorted(SUPPORT_KINDS[it.support])} below it")
            n += 1
            continue
        gap = it.lo[2] - best[0]
        if gap > 0.012:
            rep.append(f"FLOATING {it.name}: bottom {it.lo[2]:+.3f} is {gap * 100:.1f} cm above {best[1]} ({best[0]:+.3f})")
            n += 1
        elif gap < -tol_sunk:
            rep.append(f"SUNK     {it.name}: bottom {it.lo[2]:+.3f} is {-gap * 100:.1f} cm below {best[1]} ({best[0]:+.3f})")
            n += 1
    return n


def check_intersections(items, rep):
    walls = [i for i in items if i.kind in ("wall", "garden_wall")]
    glass = [i for i in items if i.kind in ("glass", "frame", "door")]
    furn = [i for i in items if i.kind in FURN]
    trees = [i for i in items if i.kind in ("tree", "tree_canopy")]
    plants = [i for i in items if i.kind in ("plant",)]
    roof = [i for i in items if i.kind == "roof"]
    ceilings = [i for i in items if i.kind == "ceiling"]
    n = 0

    def bbox_overlap(a, b, pad=0.0):
        return all(a.lo[k] - pad < b.hi[k] and b.lo[k] - pad < a.hi[k] for k in range(3))

    def test(group_a, group_b, label, shrink=0.004, same=False):
        nonlocal n
        seen = set()
        for a in group_a:
            for b in group_b:
                if a is b or (same and (b.name, a.name) in seen):
                    continue
                seen.add((a.name, b.name))
                if b.name in a.allow or a.name in b.allow or b.kind in a.allow or a.kind in b.allow:
                    continue
                if a.props.get("hv_parent") == b.name or b.props.get("hv_parent") == a.name:
                    continue
                if not bbox_overlap(a, b):
                    continue
                if a.bvh(shrink).overlap(b.bvh(shrink)):
                    rep.append(f"INTERSECT {label}: {a.name} × {b.name}")
                    n += 1

    test(furn, walls, "furniture/wall")
    test(furn, glass, "furniture/glazing-or-door")
    test(furn, ceilings, "furniture/ceiling")
    test([f for f in furn if f.kind != "decor"], [f for f in furn if f.kind != "decor"], "furniture/furniture", same=True)
    test(trees, roof + walls, "tree/building", shrink=0.01)
    test(plants, walls + roof, "plant/building", shrink=0.01)
    return n


def check_openings(spec, items, rep):
    """Each opening must be clear of ALL wall geometry through the full wall thickness, while the
    sill and header pieces of the named wall must still exist."""
    byname = {i.name: i for i in items}
    walls = [i for i in items if i.kind in ("wall", "garden_wall")]
    top = spec["levels"]["wall_top"]
    n = 0

    def blocked(px, py, z, nx, ny, th, group):
        st = Vector((px - nx * (th / 2 + 0.3), py - ny * (th / 2 + 0.3), z))
        for w in group:
            if not (w.lo[0] - 0.4 <= px <= w.hi[0] + 0.4 and w.lo[1] - 0.4 <= py <= w.hi[1] + 0.4):
                continue
            if ray_all(w.bvh(), st, (nx, ny, 0), th + 0.6):
                return w.name
        return None

    for o in spec["openings"]:
        w = byname.get(f"Wall_{o['wall']}")
        if w is None:
            rep.append(f"OPENING  {o['id']}: wall object Wall_{o['wall']} missing")
            n += 1
            continue
        f = S.opening_frame(spec, o)
        cx, cy = f["center"]
        nx, ny = f["normal"]
        th = f["thickness"]
        for z in (o["sill"] + 0.05, (o["sill"] + o["head"]) / 2, o["head"] - 0.05):
            steps = max(2, int((f["t1"] - f["t0"]) / 0.2))
            for t in [f["t0"] + 0.05 + k * (f["width"] - 0.1) / steps for k in range(steps + 1)]:
                px, py = (t, cy) if f["axis"] == "x" else (cx, t)
                hit = blocked(px, py, z, nx, ny, th, walls)
                if hit:
                    rep.append(f"OPENING  {o['id']}: not cut through at t={t:.2f}, z={z:.2f} (hits {hit})")
                    n += 1
                    break
            else:
                continue
            break
        if o["sill"] > 0.05 and not blocked(cx, cy, o["sill"] / 2, nx, ny, th, [w]):
            rep.append(f"OPENING  {o['id']}: no wall below sill (expected solid sill)")
            n += 1
        if o["head"] < top - 0.04 and not blocked(cx, cy, (o["head"] + top) / 2, nx, ny, th, [w]):
            rep.append(f"OPENING  {o['id']}: no wall above head (expected header)")
            n += 1
    return n


def check_doors(spec, items, rep):
    n = 0
    obstacles = [i for i in items if i.kind in ("wall", "garden_wall", "door", "frame", "glass") or i.kind in FURN]
    for o in spec["openings"]:
        if o["type"] != "door":
            continue
        sw = S.door_swing(spec, o)
        H = Vector((sw["hinge"][0], sw["hinge"][1], 0))
        C = Vector((sw["closed_end"][0], sw["closed_end"][1], 0))
        c = (C - H).normalized()
        nv = Vector((sw["frame"]["normal"][0], sw["frame"]["normal"][1], 0))
        r = sw["radius"]
        blocked = []
        for deg in range(5, 91, 5):
            th = math.radians(deg)
            d = c * math.cos(th) + nv * math.sin(th)
            for z in (0.08, 1.0, 1.95):
                o3 = H + d * 0.04 + Vector((0, 0, z))
                for ob in obstacles:
                    if ob.name in (f"Door_{o['id']}", f"Handle_{o['id']}"):
                        continue
                    # cheap bbox reject
                    p_end = H + d * r
                    if (max(o3.x, p_end.x) < ob.lo[0] or min(o3.x, p_end.x) > ob.hi[0] or
                            max(o3.y, p_end.y) < ob.lo[1] or min(o3.y, p_end.y) > ob.hi[1] or
                            z < ob.lo[2] or z > ob.hi[2]):
                        continue
                    loc, _, _, dist = ob.bvh().ray_cast(o3, d, r - 0.06)
                    if loc is not None:
                        blocked.append((deg, z, ob.name))
                        break
        if blocked:
            names = sorted({b[2] for b in blocked})
            degs = sorted({b[0] for b in blocked})
            rep.append(f"DOOR     {o['id']}: swing blocked at {degs[0]}–{degs[-1]}° by {', '.join(names)}")
            n += 1
    return n


def check_normals(rep):
    n = 0
    for ob in bpy.data.objects:
        if ob.type != "MESH" or ob.hide_render or ob.get("hv_kind") in ("plant", "leaf"):
            continue
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        closed = all(e.is_manifold for e in bm.edges) and len(bm.edges) > 0
        if closed:
            vol = bm.calc_volume(signed=True)
            if vol < -1e-9:
                rep.append(f"NORMALS  {ob.name}: closed mesh with negative volume ({vol:.4f}) — faces point inward")
                n += 1
        bm.free()
        # object-level mirror (negative scale) also flips normals at render time
        if ob.matrix_world.determinant() < 0:
            rep.append(f"NORMALS  {ob.name}: negative-determinant transform (mirrored)")
            n += 1
    return n


def check_rooms(spec, items, rep):
    rooms = S.by_id(spec["rooms"])
    n = 0
    for it in items:
        if it.kind not in FURN or not it.room or it.room not in rooms:
            continue
        poly = rooms[it.room]["poly"]
        for (x, y) in ((it.lo[0] + 0.005, it.lo[1] + 0.005), (it.hi[0] - 0.005, it.lo[1] + 0.005),
                       (it.lo[0] + 0.005, it.hi[1] - 0.005), (it.hi[0] - 0.005, it.hi[1] - 0.005)):
            if not S.point_in_poly((x, y), poly):
                rep.append(f"ROOM     {it.name}: footprint corner ({x:.2f},{y:.2f}) outside {it.room}")
                n += 1
                break
        ceil = rooms[it.room]["ceiling"]
        if it.hi[2] > ceil + 0.001:
            rep.append(f"ROOM     {it.name}: top {it.hi[2]:.2f} above ceiling {ceil:.2f}")
            n += 1
    return n


def plan_compare(spec, items, out_png, z=1.0, res=0.04):
    """Rasterize the wall section at height z from the model and from the spec; compare."""
    walls = [i for i in items if i.kind == "wall"]
    x0, y0, x1, y1 = -0.6, -11.9, 19.2, 7.1
    nx, ny = int((x1 - x0) / res), int((y1 - y0) / res)
    model = np.zeros((ny, nx), bool)
    spec_m = np.zeros((ny, nx), bool)
    wall_ops = {}
    for o in spec["openings"]:
        wall_ops.setdefault(o["wall"], []).append(o)
    rects = [(w["rect"], wall_ops.get(w["id"], [])) for w in spec["walls"]]
    for j in range(ny):
        y = y0 + (j + 0.5) * res
        for i in range(nx):
            x = x0 + (i + 0.5) * res
            for (rx0, ry0, rx1, ry1), ops in rects:
                if rx0 <= x <= rx1 and ry0 <= y <= ry1:
                    t = x if (rx1 - rx0) >= (ry1 - ry0) else y
                    cut = any(o["range"][0] <= t <= o["range"][1] and o["sill"] <= z <= o["head"] for o in ops)
                    spec_m[j, i] = not cut
                    break
    # model: vertical parity test from z upward (walls are closed)
    for w in walls:
        bvh = w.bvh()
        i0 = max(0, int((w.lo[0] - x0) / res) - 1)
        i1 = min(nx, int((w.hi[0] - x0) / res) + 2)
        j0 = max(0, int((w.lo[1] - y0) / res) - 1)
        j1 = min(ny, int((w.hi[1] - y0) / res) + 2)
        for j in range(j0, j1):
            y = y0 + (j + 0.5) * res
            for i in range(i0, i1):
                x = x0 + (i + 0.5) * res
                hits = ray_all(bvh, (x, y, z), (0, 0, 1), 5.0)
                if len(hits) % 2 == 1:
                    model[j, i] = True
    # ignore 1-cell borders (rasterization edge effects)
    diff = model ^ spec_m
    core = diff.copy()
    core[1:, :] &= diff[:-1, :]
    core[:-1, :] &= diff[1:, :]
    core[:, 1:] &= diff[:, :-1]
    core[:, :-1] &= diff[:, 1:]
    pct = 100.0 * core.sum() / max(1, spec_m.sum())
    try:
        from PIL import Image
        img = np.full((ny, nx, 3), 255, np.uint8)
        img[spec_m & model] = (60, 60, 60)
        img[spec_m & ~model] = (30, 90, 230)    # in spec, missing in model: blue
        img[model & ~spec_m] = (230, 40, 40)    # in model, not in spec: red
        Image.fromarray(img[::-1]).resize((nx * 2, ny * 2), Image.NEAREST).save(out_png)
    except ImportError:
        pass
    return pct, int(core.sum())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default=os.path.join(S.ROOT, "scene", "house.blend"))
    ap.add_argument("--out", default=os.path.join(S.ROOT, "renders", "checks", "latest"))
    a = ap.parse_args()
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    spec = S.load_spec()
    os.makedirs(a.out, exist_ok=True)
    items = collect()
    rep = []
    counts = {
        "support": check_support(items, rep),
        "intersections": check_intersections(items, rep),
        "openings": check_openings(spec, items, rep),
        "door_swing": check_doors(spec, items, rep),
        "normals": check_normals(rep),
        "rooms": check_rooms(spec, items, rep),
    }
    pct, cells = plan_compare(spec, items, os.path.join(a.out, "plan_vs_model_z1.png"))
    counts["plan_mismatch_cells"] = cells
    summary = [f"objects checked: {len(items)}"] + [f"{k}: {v}" for k, v in counts.items()] + \
              [f"wall section @1.0 m vs spec: {pct:.2f}% mismatch ({cells} interior cells)"]
    text = "\n".join(summary + ["", *rep]) + "\n"
    with open(os.path.join(a.out, "report.txt"), "w") as f:
        f.write(text)
    print(text)


if __name__ == "__main__":
    main()
