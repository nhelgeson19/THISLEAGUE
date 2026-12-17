"""Slab, walls (with boolean-cut openings), ceilings, roof, windows, sliders, doors."""
import math

import bpy
from mathutils import Matrix, Vector

import bl_util as U
import spec_lib as S

FRAME_FW = 0.05      # visible face width of window frame members
FRAME_FD = 0.08      # frame depth
SLIDER_FW = 0.06
SLIDER_FD = 0.14
GLASS_T = 0.012


def _outside_sign(spec, op, frame):
    """+1 if the outside of an exterior wall is along +normal, else -1."""
    cx, cy = frame["center"]
    nx, ny = frame["normal"]
    th = frame["thickness"]
    probe = (cx + nx * (th / 2 + 0.05), cy + ny * (th / 2 + 0.05))
    inside = any(S.point_in_poly(probe, r["poly"]) for r in spec["rooms"])
    return -1 if inside else 1


def _opening_matrix(frame):
    """Local frame: X along the wall from t0, Y = z × X (wall normal), origin at wall centerline."""
    x0, y0, x1, y1 = frame["rect"]
    if frame["axis"] == "x":
        origin = Vector((frame["t0"], (y0 + y1) / 2, 0.0))
        X = Vector((1, 0, 0))
    else:
        origin = Vector(((x0 + x1) / 2, frame["t0"], 0.0))
        X = Vector((0, 1, 0))
    Z = Vector((0, 0, 1))
    Y = Z.cross(X)
    m = Matrix.Identity(4)
    for i in range(3):
        m[i][0], m[i][1], m[i][2], m[i][3] = X[i], Y[i], Z[i], origin[i]
    return m, Y


def build_slab(spec, mats, col):
    fp = S.footprint_poly(spec)
    t = spec["levels"]["slab_thickness"]
    ob = U.prism("Slab", fp, -t, 0.0, col, mats["concrete_floor"])
    U.tag(ob, "slab")
    return ob


def build_walls(spec, mats, col):
    top = spec["levels"]["wall_top"]
    out = []
    for w in spec["walls"]:
        x0, y0, x1, y1 = w["rect"]
        ob = U.box(f"Wall_{w['id']}", x0, y0, 0.0, x1, y1, top, col, mats["plaster"])
        cutters = []
        for o in S.wall_openings(spec, w["id"]):
            a, b = o["range"]
            z0 = o["sill"] if o["sill"] > 0 else -0.05
            z1 = o["head"]
            if S.wall_axis(w["rect"]) == "x":
                c = U.box(f"cut_{o['id']}", a, y0 - 0.1, z0, b, y1 + 0.1, z1, col)
            else:
                c = U.box(f"cut_{o['id']}", x0 - 0.1, a, z0, x1 + 0.1, b, z1, col)
            cutters.append(c)
        U.boolean_cut(ob, cutters)
        U.tag(ob, "wall", wall_id=w["id"], wall_kind=w["kind"])
        out.append(ob)
    return out


def build_garden_walls(spec, mats, col):
    site = spec["site"]
    gates = site.get("gates", [])
    out = []
    for gw in site["garden_walls"]:
        x0, y0, x1, y1 = gw["rect"]
        ob = U.box(f"GardenWall_{gw['id']}", x0, y0, site["ground_z"] - 0.1, x1, y1, gw["height"], col, mats["plaster"])
        cutters = []
        for g in gates:
            if g["wall"] != gw["id"]:
                continue
            a, b = g["range"]
            if S.wall_axis(gw["rect"]) == "x":
                cutters.append(U.box("cut_gate", a, y0 - 0.1, -0.5, b, y1 + 0.1, g["head"] + 0.5, col))
            else:
                cutters.append(U.box("cut_gate", x0 - 0.1, a, -0.5, x1 + 0.1, b, g["head"] + 0.5, col))
        U.boolean_cut(ob, cutters)
        U.tag(ob, "garden_wall", support="ground", sink_ok=0.15)
        out.append(ob)
        # coping cap (slightly proud, oak-free: plaster cap reads cleaner)
    for g in gates:
        gw = S.by_id(site["garden_walls"])[g["wall"]]
        x0, y0, x1, y1 = gw["rect"]
        a, b = g["range"]
        slats = []
        n = 9
        gap = 0.012
        sw = ((b - a) - 0.04 - gap * (n - 1)) / n
        for i in range(n):
            s0 = a + 0.02 + i * (sw + gap)
            if S.wall_axis(gw["rect"]) == "y":
                xm = (x0 + x1) / 2
                slats.append(U.box(f"gate_slat{i}", xm - 0.02, s0, 0.02, xm + 0.02, s0 + sw, g["head"] - 0.08, col, mats["oak_exterior"]))
            else:
                ym = (y0 + y1) / 2
                slats.append(U.box(f"gate_slat{i}", s0, ym - 0.02, 0.02, s0 + sw, ym + 0.02, g["head"] - 0.08, col, mats["oak_exterior"]))
        gate = U.join(slats, f"Gate_{g['id']}")
        U.tag(gate, "gate")
    return out


def build_ceilings(spec, mats, col):
    out = []
    for r in spec["rooms"]:
        z = r["ceiling"]
        ob = U.prism(f"Ceiling_{r['id']}", r["poly"], z, z + 0.02, col, mats["ceiling"])
        U.tag(ob, "ceiling", room=r["id"])
        out.append(ob)
    return out


def build_roof(spec, mats, col):
    rf = spec["roof"]
    z0 = rf["z_bottom"]
    ob = U.prism("Roof", rf["outline"], z0, z0 + rf["thickness"], col)
    U.set_material_by_normal(ob, {"top": mats["roof_membrane"], "bottom": mats["soffit"], "side": mats["fascia"]})
    U.tag(ob, "roof")
    # Thin raised metal drip edge along the perimeter top, so the fascia reads as a crisp cap
    return ob


def _frame_parts(name, W, s, h, n, y_f, col, mats, out_sign):
    """Fixed window: perimeter + mullions + glass panes, in opening-local coords."""
    fw, fd = FRAME_FW, FRAME_FD
    parts, glass = [], []
    fy0, fy1 = y_f - fd / 2, y_f + fd / 2
    parts.append(U.box(f"{name}_jl", 0, fy0, s, fw, fy1, h, col))
    parts.append(U.box(f"{name}_jr", W - fw, fy0, s, W, fy1, h, col))
    parts.append(U.box(f"{name}_hd", fw, fy0, h - fw, W - fw, fy1, h, col))
    parts.append(U.box(f"{name}_sl", fw, fy0, s, W - fw, fy1, s + fw, col))
    xs = [fw]
    for k in range(1, n):
        xm = k * W / n
        parts.append(U.box(f"{name}_m{k}", xm - fw / 2, fy0, s + fw, xm + fw / 2, fy1, h - fw, col))
        xs += [xm - fw / 2, xm + fw / 2]
    xs.append(W - fw)
    for k in range(n):
        gx0, gx1 = xs[2 * k], xs[2 * k + 1]
        glass.append(U.box(f"{name}_g{k}", gx0, y_f - GLASS_T / 2, s + fw, gx1, y_f + GLASS_T / 2, h - fw, col))
    return parts, glass


def _slider_parts(name, W, s, h, n, y_f, col, open_panels=None):
    """open_panels: {panel_index: fraction} slides that panel toward -x over its neighbour."""
    fw, fd = SLIDER_FW, SLIDER_FD
    parts, glass = [], []
    fy0, fy1 = y_f - fd / 2, y_f + fd / 2
    parts.append(U.box(f"{name}_jl", 0, fy0, s, fw, fy1, h, col))
    parts.append(U.box(f"{name}_jr", W - fw, fy0, s, W, fy1, h, col))
    parts.append(U.box(f"{name}_hd", fw, fy0, h - fw, W - fw, fy1, h, col))
    parts.append(U.box(f"{name}_tr", fw, fy0, s, W - fw, fy1, s + 0.02, col))  # flush bottom track
    ov = 0.05
    inner = W - 2 * fw
    pw = (inner + (n - 1) * ov) / n
    st, rl, pd = 0.045, 0.06, 0.045
    for k in range(n):
        px0 = fw + k * (pw - ov) - float((open_panels or {}).get(str(k), 0.0)) * (pw - ov)
        px1 = px0 + pw
        off = 0.03 if k % 2 == 0 else -0.03
        py0, py1 = y_f + off - pd / 2, y_f + off + pd / 2
        z0, z1 = s + 0.02, h - fw
        parts.append(U.box(f"{name}_p{k}l", px0, py0, z0, px0 + st, py1, z1, col))
        parts.append(U.box(f"{name}_p{k}r", px1 - st, py0, z0, px1, py1, z1, col))
        parts.append(U.box(f"{name}_p{k}t", px0 + st, py0, z1 - rl, px1 - st, py1, z1, col))
        parts.append(U.box(f"{name}_p{k}b", px0 + st, py0, z0, px1 - st, py1, z0 + rl, col))
        glass.append(U.box(f"{name}_g{k}", px0 + st, y_f + off - GLASS_T / 2, z0 + rl, px1 - st, y_f + off + GLASS_T / 2, z1 - rl, col))
    return parts, glass


def build_windows(spec, mats, col):
    created = []
    for o in spec["openings"]:
        if o["type"] not in ("window", "slider"):
            continue
        f = S.opening_frame(spec, o)
        m, Y = _opening_matrix(f)
        nvec = Vector((f["normal"][0], f["normal"][1], 0))
        # out direction in world, then express as sign along local Y
        out_sign = _outside_sign(spec, o, f)
        out_world = nvec * out_sign
        ys = 1 if out_world.dot(Y) > 0 else -1
        th = f["thickness"]
        W, s, h = f["width"], o["sill"], o["head"]
        n = o.get("panels", 1)
        if o["type"] == "slider":
            y_f = ys * (th / 2 - SLIDER_FD / 2 - 0.03)
            parts, glass = _slider_parts(f"Win_{o['id']}", W, s, h, n, y_f, col, o.get("open_panels"))
        else:
            y_f = ys * (th / 2 - FRAME_FD / 2 - 0.06)
            parts, glass = _frame_parts(f"Win_{o['id']}", W, s, h, n, y_f, col, mats, ys)
        fr = U.join(parts, f"Frame_{o['id']}")
        gl = U.join(glass, f"Glass_{o['id']}")
        for ob, mat, kind in ((fr, mats["bronze"], "frame"), (gl, mats["glass"], "glass")):
            ob.data.materials.clear()
            ob.data.materials.append(mat)
            ob.matrix_world = m
            U.tag(ob, kind, opening=o["id"])
            created.append(ob)
    return created


def build_doors(spec, mats, col):
    created = []
    for o in spec["openings"]:
        if o["type"] != "door":
            continue
        sw = S.door_swing(spec, o)
        H = Vector((sw["hinge"][0], sw["hinge"][1], 0.0))
        C = Vector((sw["closed_end"][0], sw["closed_end"][1], 0.0))
        n = Vector((sw["frame"]["normal"][0], sw["frame"]["normal"][1], 0.0))
        c = (C - H).normalized()
        W = sw["radius"]
        leaf_t = 0.06 if o["id"] == "front_door" else 0.04
        cz = c.cross(n).z
        y0, y1 = (-leaf_t, 0.0) if cz > 0 else (0.0, leaf_t)
        # build leaf in local coords: X along leaf, Y thickness, Z up; origin at hinge
        mat = mats["oak"] if o.get("leaf", "oak") == "oak" else mats["oak"]
        ob = U.box(f"Door_{o['id']}", 0.005, y0, 0.005, W - 0.008, y1, o["head"] - 0.008, col, mat)
        # orientation basis at theta=0: X=c, Y=z×c
        open_deg = o.get("open_deg", 0.0 if o["id"] == "front_door" else 80.0)
        th = math.radians(open_deg)
        d = c * math.cos(th) + n * math.sin(th)
        Yv = Vector((0, 0, 1)).cross(d)
        m = Matrix.Identity(4)
        for i in range(3):
            m[i][0], m[i][1], m[i][2], m[i][3] = d[i], Yv[i], (0, 0, 1)[i], H[i]
        ob.matrix_world = m
        U.tag(ob, "door", opening=o["id"], open_deg=open_deg)
        # handle: small bronze bar on both faces near the free edge
        hx = W - 0.08
        hz = 1.0 if o["id"] != "front_door" else 1.05
        hlen = 0.14 if o["id"] != "front_door" else 0.9
        hdl = []
        for side in (-1, 1):
            ya, yb = (y1, y1 + 0.03) if side > 0 else (y0 - 0.03, y0)
            hdl.append(U.box(f"hdl{side}", hx - 0.012, ya, hz - hlen / 2, hx + 0.012, yb, hz + hlen / 2, col, mats["bronze"]))
        h = U.join(hdl, f"Handle_{o['id']}")
        h.parent = ob
        h.matrix_parent_inverse = Matrix.Identity(4)
        U.tag(h, "door_hardware", opening=o["id"])
        created.append(ob)
    return created


def build(spec, mats):
    col = U.collection("Architecture")
    gcol = U.collection("GardenWalls")
    rcol = U.collection("Roof")
    ccol = U.collection("Ceilings")
    wcol = U.collection("Openings")
    build_slab(spec, mats, col)
    build_walls(spec, mats, col)
    build_garden_walls(spec, mats, gcol)
    build_ceilings(spec, mats, ccol)
    build_roof(spec, mats, rcol)
    build_windows(spec, mats, wcol)
    build_doors(spec, mats, wcol)
