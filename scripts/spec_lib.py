"""Shared helpers for reading spec/house.json. No Blender dependency."""
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC_PATH = os.path.join(ROOT, "spec", "house.json")
SQFT_PER_M2 = 10.7639


def load_spec(path=SPEC_PATH):
    with open(path) as f:
        return json.load(f)


def by_id(items):
    return {it["id"]: it for it in items}


def wall_axis(rect):
    """'x' if the wall runs east-west (long in x), else 'y'."""
    x0, y0, x1, y1 = rect
    return "x" if (x1 - x0) >= (y1 - y0) else "y"


def wall_thickness(rect):
    x0, y0, x1, y1 = rect
    return min(x1 - x0, y1 - y0)


def poly_area(poly):
    a = 0.0
    for i in range(len(poly)):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % len(poly)]
        a += x0 * y1 - x1 * y0
    return abs(a) / 2.0


def poly_centroid(poly):
    a = 0.0
    cx = cy = 0.0
    for i in range(len(poly)):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % len(poly)]
        c = x0 * y1 - x1 * y0
        a += c
        cx += (x0 + x1) * c
        cy += (y0 + y1) * c
    a *= 0.5
    return (cx / (6 * a), cy / (6 * a))


def poly_bbox(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def point_in_poly(pt, poly):
    x, y = pt
    inside = False
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        if (y0 > y) != (y1 > y):
            xi = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
            if x < xi:
                inside = not inside
    return inside


def wall_openings(spec, wall_id):
    return [o for o in spec["openings"] if o["wall"] == wall_id]


def solid_pieces(rect, ranges):
    """Split a wall rect along its long axis into solid pieces between full-height gaps.
    ranges: list of (t0, t1). Returns list of rects."""
    x0, y0, x1, y1 = rect
    axis = wall_axis(rect)
    lo, hi = (x0, x1) if axis == "x" else (y0, y1)
    cuts = sorted((max(lo, a), min(hi, b)) for a, b in ranges)
    pieces, cur = [], lo
    for a, b in cuts:
        if a > cur + 1e-6:
            pieces.append((cur, a))
        cur = max(cur, b)
    if hi > cur + 1e-6:
        pieces.append((cur, hi))
    out = []
    for a, b in pieces:
        out.append([a, y0, b, y1] if axis == "x" else [x0, a, x1, b])
    return out


def opening_frame(spec, op):
    """Geometry of an opening: axis, wall rect, center, and unit normal pointing into
    op['swing_into'] (or toward +y/+x by default)."""
    walls = by_id(spec["walls"] + spec["site"].get("garden_walls", []))
    w = walls[op["wall"]]
    x0, y0, x1, y1 = w["rect"]
    axis = wall_axis(w["rect"])
    t0, t1 = op["range"]
    if axis == "x":
        center = ((t0 + t1) / 2, (y0 + y1) / 2)
    else:
        center = ((x0 + x1) / 2, (t0 + t1) / 2)
    normal = (0.0, 1.0) if axis == "x" else (1.0, 0.0)
    room_id = op.get("swing_into")
    if room_id:
        room = by_id(spec["rooms"])[room_id]
        # probe a point just off each face; whichever lands in the room wins
        th = wall_thickness(w["rect"])
        probe = (center[0] + normal[0] * (th / 2 + 0.05), center[1] + normal[1] * (th / 2 + 0.05))
        if not point_in_poly(probe, room["poly"]):
            normal = (-normal[0], -normal[1])
    return {
        "axis": axis,
        "rect": w["rect"],
        "t0": t0,
        "t1": t1,
        "width": t1 - t0,
        "center": center,
        "normal": normal,
        "thickness": wall_thickness(w["rect"]),
    }


def door_swing(spec, op):
    """Return hinge point (on the room-side wall face), closed-leaf end, open-leaf end,
    and radius for a hinged door."""
    f = opening_frame(spec, op)
    th = f["thickness"]
    nx, ny = f["normal"]
    cx, cy = f["center"]
    face = (cx + nx * th / 2, cy + ny * th / 2)
    if f["axis"] == "x":
        hinge_t = f["t0"] if op.get("hinge", "min") == "min" else f["t1"]
        other_t = f["t1"] if op.get("hinge", "min") == "min" else f["t0"]
        hinge = (hinge_t, face[1])
        closed_end = (other_t, face[1])
    else:
        hinge_t = f["t0"] if op.get("hinge", "min") == "min" else f["t1"]
        other_t = f["t1"] if op.get("hinge", "min") == "min" else f["t0"]
        hinge = (face[0], hinge_t)
        closed_end = (face[0], other_t)
    r = f["width"]
    open_end = (hinge[0] + nx * r, hinge[1] + ny * r)
    return {"hinge": hinge, "closed_end": closed_end, "open_end": open_end, "radius": r, "frame": f}


def gross_area(spec):
    """Outside-face footprint area of the house, from the exterior wall bounding boxes.
    This design is an L of two rectangles: north bar + east wing."""
    ext = [w["rect"] for w in spec["walls"] if w["kind"] == "exterior"]
    xs = [r[0] for r in ext] + [r[2] for r in ext]
    ys = [r[1] for r in ext] + [r[3] for r in ext]
    # Use the roof-less footprint polygon derived from the L
    fp = footprint_poly(spec)
    return poly_area(fp)


def footprint_poly(spec):
    """House outline (outside faces). Derived from the exterior walls of this L plan."""
    w = by_id(spec["walls"])
    n = w["ext_n"]["rect"]
    sb = w["ext_s_bar"]["rect"]
    e = w["ext_e"]["rect"]
    ww = w["ext_w_wing"]["rect"]
    sw = w["ext_s_wing"]["rect"]
    west = w["ext_w"]["rect"]
    return [
        [west[0], n[3]],
        [e[2], n[3]],
        [e[2], sw[1]],
        [ww[0], sw[1]],
        [ww[0], sb[1]],
        [west[0], sb[1]],
    ]


def sun_vector(az_deg, el_deg):
    """Unit vector pointing TOWARD the sun. Azimuth clockwise from north (+y)."""
    az = math.radians(az_deg)
    el = math.radians(el_deg)
    return (math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el))
