"""Draw a dimensioned floor plan (SVG + PNG) from spec/house.json.

usage: python scripts/plan.py [--out plan/floor_plan]
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Arc, Circle, Polygon, Rectangle  # noqa: E402

import spec_lib as S  # noqa: E402

WALL = "#1d1d1b"
GWALL = "#6b6760"
GLASS = "#3a7ca5"
DIM = "#8a3b12"
TXT = "#222"


def rect_patch(r, **kw):
    x0, y0, x1, y1 = r
    return Rectangle((x0, y0), x1 - x0, y1 - y0, **kw)


def dim_line(ax, p0, p1, offset, text=None, side=1, fs=7):
    """Dimension between p0 and p1 (axis-aligned), offset perpendicular by `offset`."""
    (x0, y0), (x1, y1) = p0, p1
    horiz = abs(y1 - y0) < 1e-9
    if horiz:
        y = y0 + offset
        ax.plot([x0, x1], [y, y], color=DIM, lw=0.6)
        for x in (x0, x1):
            ax.plot([x, x], [y0 + 0.1 * math.copysign(1, offset), y + 0.15 * math.copysign(1, offset)], color=DIM, lw=0.5)
            ax.plot([x - 0.12, x + 0.12], [y - 0.12, y + 0.12], color=DIM, lw=0.8)
        L = abs(x1 - x0)
        ax.text((x0 + x1) / 2, y + 0.12 * math.copysign(1, offset), text or f"{L:.2f}", color=DIM, fontsize=fs,
                ha="center", va="bottom" if offset > 0 else "top")
    else:
        x = x0 + offset
        ax.plot([x, x], [y0, y1], color=DIM, lw=0.6)
        for y in (y0, y1):
            ax.plot([x0 + 0.1 * math.copysign(1, offset), x + 0.15 * math.copysign(1, offset)], [y, y], color=DIM, lw=0.5)
            ax.plot([x - 0.12, x + 0.12], [y - 0.12, y + 0.12], color=DIM, lw=0.8)
        L = abs(y1 - y0)
        ax.text(x + 0.12 * math.copysign(1, offset), (y0 + y1) / 2, text or f"{L:.2f}", color=DIM, fontsize=fs,
                ha="left" if offset > 0 else "right", va="center", rotation=90)


FURN_FC, FURN_EC = "#e8e3d9", "#8f897e"


def _orect(ax, cx, cy, w, d, rot, **kw):
    """Rectangle of w x d centred on (cx, cy), rotated rot degrees."""
    a = math.radians(rot)
    ca, sa = math.cos(a), math.sin(a)
    pts = [(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in
           ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2))]
    ax.add_patch(Polygon(pts, closed=True, **kw))


def _local(f, x, y):
    a = math.radians(f.get("rot", 0))
    px, py = f["pos"]
    return px + x * math.cos(a) - y * math.sin(a), py + x * math.sin(a) + y * math.cos(a)


def draw_furniture(ax, spec):
    """Interior furniture footprints from spec['furniture'] (rugs dashed, plants as circles)."""
    kw = dict(fc=FURN_FC, ec=FURN_EC, lw=0.35)
    for f in spec.get("furniture", []):
        t = f["type"]
        x, y = f["pos"]
        w, d = f["size"][0], f["size"][1]
        rot = f.get("rot", 0)
        if t in ("pendants", "art", "water_heater"):
            continue
        if t == "rug":
            _orect(ax, x, y, w, d, rot, fc="#f1ede5", ec="#b7afa2", lw=0.4, ls=(0, (2, 1.5)), zorder=1.1)
        elif t in ("potted_tree", "potted_plant"):
            ax.add_patch(Circle((x, y), w / 2, fc="none", ec="#7d8f62", lw=0.4, zorder=1.3))
            ax.add_patch(Circle((x, y), w * (1.3 if t == "potted_tree" else 0.75), fc="#c9d6b4", ec="none",
                                alpha=0.5, zorder=1.25))
        elif t in ("side_table", "floor_lamp"):
            ax.add_patch(Circle((x, y), w / 2, zorder=1.3, **kw))
        elif t == "stools":
            n = f.get("count", 3)
            for i in range(n):
                sx, sy = _local(f, -w / 2 + w * (i + 0.5) / n, 0)
                ax.add_patch(Circle((sx, sy), 0.18, zorder=1.3, **kw))
        elif t == "dining_table":
            _orect(ax, x, y, w, d, rot, zorder=1.3, **kw)
            per = f.get("chairs", 6) // 2
            for i in range(per):
                cx = -w / 2 + w * (i + 0.5) / per
                for side in (-1, 1):
                    px, py = _local(f, cx, side * (d / 2 + 0.12))
                    _orect(ax, px, py, 0.46, 0.46, rot, zorder=1.2, **kw)
        elif t == "bed":
            _orect(ax, x, y, w, d, rot, zorder=1.3, **kw)
            pw = (w - 0.12) / 2
            for s in (-1, 1):
                px, py = _local(f, s * (pw / 2 + 0.02), d / 2 - 0.3)
                _orect(ax, px, py, pw - 0.04, 0.32, rot, fc="#f8f6f1", ec=FURN_EC, lw=0.3, zorder=1.35)
            px, py = _local(f, 0, -d / 2 + 0.46)
            _orect(ax, px, py, w + 0.08, 0.48, rot, fc="#d9cfc0", ec=FURN_EC, lw=0.3, zorder=1.35)
        elif t in ("kitchen_run", "island", "vanity", "laundry", "tall_units", "wardrobe", "shower"):
            _orect(ax, x, y, w, d, rot, fc="#dedad2", ec=FURN_EC, lw=0.4, zorder=1.3)
            if t == "kitchen_run" and "sink_x" in f:
                sx, sy = _local(f, f["sink_x"] - x, 0)
                _orect(ax, sx, sy, 0.76, 0.42, rot, fc="#f4f3f0", ec=FURN_EC, lw=0.3, zorder=1.35)
            if t == "shower":
                px, py = _local(f, -0.31, -d / 2 + 0.035)
                _orect(ax, px, py, w - 0.62, 0.02, rot, fc=GLASS, ec="none", zorder=1.36)
        else:
            _orect(ax, x, y, w, d, rot, zorder=1.3, **kw)


def draw(spec, out_base):
    walls = S.by_id(spec["walls"])
    site = spec["site"]
    fig, ax = plt.subplots(figsize=(15, 14))
    ax.set_aspect("equal")
    ax.axis("off")

    # ---- site: lot, garden surfaces ---------------------------------------------------
    lx0, ly0, lx1, ly1 = site["lot"]
    ax.add_patch(rect_patch(site["lot"], fill=False, ec="#aaa", lw=0.6, ls=(0, (6, 3))))
    ax.text(lx0 + 0.2, ly0 + 0.2, "lot line", fontsize=6, color="#999")
    ax.add_patch(rect_patch(site["sidewalk"], fc="#e9e6e0", ec="none"))
    ax.add_patch(Polygon(site["garden_area"], closed=True, fc="#efe9dc", ec="none"))  # gravel
    for s in site["surfaces"]:
        fc = "#dcdad5" if s["material"] == "concrete_paver" else "#efe9dc"
        ax.add_patch(Polygon(s["poly"], closed=True, fc=fc, ec="#b9b5ad", lw=0.4))
    for b in site["planting_beds"]:
        ax.add_patch(rect_patch(b["rect"], fc="#d9e2c8", ec="#9aa884", lw=0.5))
    for t in site["trees"]:
        x, y = t["pos"]
        ax.add_patch(Circle((x, y), t["spread"] / 2, fc="#9db37f", ec="#6d8452", lw=0.6, alpha=0.45))
        ax.plot([x], [y], marker="+", color="#4d5e3a", ms=5)
        ax.text(x, y - t["spread"] / 2 - 0.25, f"{t['id']} multi-trunk", fontsize=5.5, ha="center", color="#4d5e3a")
    for b in site.get("boulders", []):
        ax.add_patch(Circle(b["pos"], b["size"] / 2, fc="#bdb7ab", ec="#7d776c", lw=0.5))

    # garden walls (with gate gaps)
    gates = site.get("gates", [])
    for gw in site["garden_walls"]:
        ranges = [tuple(g["range"]) for g in gates if g["wall"] == gw["id"]]
        for piece in S.solid_pieces(gw["rect"], ranges):
            ax.add_patch(rect_patch(piece, fc=GWALL, ec="none"))
    for g in gates:
        gw = S.by_id(site["garden_walls"])[g["wall"]]
        x0, y0, x1, y1 = gw["rect"]
        a, b = g["range"]
        ax.plot([(x0 + x1) / 2] * 2, [a, b], color="#8b6a43", lw=2.2)
        ax.text(x0 - 0.15, (a + b) / 2, "gate", fontsize=5.5, ha="right", va="center", color="#8b6a43")

    # ---- roof outline (dashed) -----------------------------------------------------------
    ax.add_patch(Polygon(spec["roof"]["outline"], closed=True, fill=False, ec="#555", lw=0.7, ls=(0, (4, 3))))
    ox, oy = spec["roof"]["outline"][0]
    ax.text(-0.8, -1.7, "roof edge above", fontsize=5.5, color="#555", va="bottom")

    # ---- rooms: floor tint + labels ------------------------------------------------------
    for r in spec["rooms"]:
        ax.add_patch(Polygon(r["poly"], closed=True, fc="#f7f6f3", ec="none"))
    draw_furniture(ax, spec)
    # ---- walls with openings cut ---------------------------------------------------------
    for w in spec["walls"]:
        ops = S.wall_openings(spec, w["id"])
        pieces = S.solid_pieces(w["rect"], [tuple(o["range"]) for o in ops])
        for p in pieces:
            ax.add_patch(rect_patch(p, fc=WALL, ec="none"))
        # sill/head infill for windows (show sill line)
        for o in ops:
            f = S.opening_frame(spec, o)
            x0, y0, x1, y1 = w["rect"]
            t0, t1 = o["range"]
            if o["type"] in ("window", "slider"):
                if f["axis"] == "x":
                    ym = (y0 + y1) / 2
                    if o["type"] == "slider":
                        ax.plot([t0, (t0 + t1) / 2 + 0.05], [ym - 0.04] * 2, color=GLASS, lw=1.4)
                        ax.plot([(t0 + t1) / 2 - 0.05, t1], [ym + 0.04] * 2, color=GLASS, lw=1.4)
                    else:
                        ax.plot([t0, t1], [ym, ym], color=GLASS, lw=1.4)
                    ax.plot([t0, t1], [y0, y0], color=WALL, lw=0.5)
                    ax.plot([t0, t1], [y1, y1], color=WALL, lw=0.5)
                else:
                    xm = (x0 + x1) / 2
                    if o["type"] == "slider":
                        ax.plot([xm - 0.04] * 2, [t0, (t0 + t1) / 2 + 0.05], color=GLASS, lw=1.4)
                        ax.plot([xm + 0.04] * 2, [(t0 + t1) / 2 - 0.05, t1], color=GLASS, lw=1.4)
                    else:
                        ax.plot([xm, xm], [t0, t1], color=GLASS, lw=1.4)
                    ax.plot([x0, x0], [t0, t1], color=WALL, lw=0.5)
                    ax.plot([x1, x1], [t0, t1], color=WALL, lw=0.5)
            elif o["type"] == "door":
                sw = S.door_swing(spec, o)
                h, ce, oe, rad = sw["hinge"], sw["closed_end"], sw["open_end"], sw["radius"]
                ax.plot([h[0], oe[0]], [h[1], oe[1]], color=WALL, lw=1.0)
                a0 = math.degrees(math.atan2(ce[1] - h[1], ce[0] - h[0]))
                a1 = math.degrees(math.atan2(oe[1] - h[1], oe[0] - h[0]))
                lo, hi = sorted([a0, a1])
                if hi - lo > 180:
                    lo, hi = hi, lo + 360
                ax.add_patch(Arc(h, 2 * rad, 2 * rad, theta1=lo, theta2=hi, color=WALL, lw=0.5, ls=(0, (2, 2))))

    # room labels
    for r in spec["rooms"]:
        cx, cy = S.poly_centroid(r["poly"])
        bx0, by0, bx1, by1 = S.poly_bbox(r["poly"])
        a = S.poly_area(r["poly"])
        w, h = bx1 - bx0, by1 - by0
        narrow = min(w, h) < 2.4
        label = r["name"].upper()
        if "label_at" in r:
            cx, cy = r["label_at"]
        rot = 90 if (narrow and h > 2.5 * w) else 0
        if rot:
            ax.text(cx, cy, f"{label}  {a:.1f} m²", fontsize=5.5, ha="center", va="center", color=TXT, rotation=90, weight="bold")
            continue
        fs = (5.2, 4.8, 4.5) if narrow else (8, 6.5, 6)
        if spec.get("furniture"):
            bw = max(1.3, 0.13 * len(label) * fs[0] / 8) if not narrow else 1.5
            ax.add_patch(Rectangle((cx - bw / 2, cy - 0.62), bw, 1.05, fc="#f7f6f3", ec="none", alpha=0.82, zorder=2.5))
        ax.text(cx, cy + 0.18, label, fontsize=fs[0], zorder=3, ha="center", va="bottom", color=TXT, weight="bold")
        ax.text(cx, cy + 0.05, f"{a:.1f} m²" + ("" if narrow else f"  ({a * S.SQFT_PER_M2:.0f} sf)"), fontsize=fs[1], zorder=3, ha="center", va="top", color="#555")
        ax.text(cx, cy - 0.32, f"{w:.2f} × {h:.2f}" + ("" if narrow else f"   clg {r['ceiling']:.2f}"), fontsize=fs[2], zorder=3, ha="center", va="top", color="#777")

    # garden labels
    ax.text(4.0, -5.2, "WALLED GARDEN · gravel", fontsize=8, ha="center", color="#6b6250", weight="bold")
    ax.text(3.2, -2.3, "TERRACE (concrete)", fontsize=6.5, ha="center", color="#6b6760")
    ax.text(5.2, 11.5, "ENTRY WALK", fontsize=6, ha="center", rotation=90, color="#6b6760")
    ax.text(10.0, 15.8, "SIDEWALK / STREET", fontsize=6.5, ha="center", color="#888")

    # outdoor furniture, stepping pads, fences
    for it in site.get("outdoor", []):
        if it["type"] == "stepping_pads":
            sx, sy = it["size"]
            for (x, y) in it["pts"]:
                ax.add_patch(Rectangle((x - sx / 2, y - sy / 2), sx, sy, fc="#cfccc5", ec="#9b978f", lw=0.4))
            continue
        x, y = it["pos"]
        sx, sy = it["size"][0], it["size"][1]
        ax.add_patch(Rectangle((x - sx / 2, y - sy / 2), sx, sy, fc="#c9a77c", ec="#8b6a43", lw=0.5))
        if it["type"] == "outdoor_table":
            per = it.get("chairs", 6) // 2
            for i in range(per):
                cx = x + (i - (per - 1) / 2) * 0.66
                for side in (-1, 1):
                    cy = y + side * (sy / 2 + 0.12)
                    ax.add_patch(Rectangle((cx - 0.24, cy - 0.26), 0.48, 0.52, fc="none", ec="#8b6a43", lw=0.4))
    for f in site.get("fences", []):
        (xa, ya), (xb, yb) = f["a"], f["b"]
        ax.plot([xa, xb], [ya, yb], color="#8b6a43", lw=1.0, ls=(0, (1, 1)))

    # ---- dimensions ------------------------------------------------------------------------
    fp = S.footprint_poly(spec)
    n = walls["ext_n"]["rect"]
    e = walls["ext_e"]["rect"]
    sw = walls["ext_s_wing"]["rect"]
    ww = walls["ext_w_wing"]["rect"]
    sb = walls["ext_s_bar"]["rect"]
    W = walls["ext_w"]["rect"]
    dim_line(ax, (W[0], n[3]), (e[2], n[3]), 1.8)                     # overall north 18.60
    # north chain: west wall -> front door -> ... -> east
    chain = [W[0], 4.6, 5.8, 13.2, 16.6, e[2]]
    for a, b in zip(chain[:-1], chain[1:]):
        dim_line(ax, (a, n[3]), (b, n[3]), 1.15, fs=6)
    dim_line(ax, (e[2], sw[1]), (e[2], n[3]), 1.6)                    # overall east 18.00
    dim_line(ax, (e[2], sb[1]), (e[2], n[3]), 0.9, fs=6)              # bar depth 6.60
    dim_line(ax, (e[2], sw[1]), (e[2], sb[1]), 0.9, fs=6)             # wing length 11.40
    dim_line(ax, (ww[0], sw[1]), (e[2], sw[1]), -3.1)                 # wing width 7.50
    # glass wall dimension
    gw_op = S.by_id(spec["openings"])["glass_wall"]
    dim_line(ax, (gw_op["range"][0], sb[1]), (gw_op["range"][1], sb[1]), -1.15, text=f"sliding glass {gw_op['range'][1]-gw_op['range'][0]:.2f}", fs=6)
    dim_line(ax, (W[0], sb[1]), (W[0], n[3]), -1.3)                   # west 6.60
    gws = S.by_id(site["garden_walls"])
    dim_line(ax, (W[0], gws["gw_s"]["rect"][1]), (W[0], sb[1]), -1.3, fs=7)  # garden depth
    dim_line(ax, (gws["gw_s"]["rect"][0], gws["gw_s"]["rect"][1]), (ww[0], gws["gw_s"]["rect"][1]), -0.9, fs=7)

    # ---- north arrow, scale bar, title ----------------------------------------------------
    ax.annotate("", xy=(24.5, 12.0), xytext=(24.5, 10.2), arrowprops=dict(arrowstyle="-|>", color="k", lw=1.2))
    ax.text(24.5, 12.25, "N", ha="center", fontsize=11, weight="bold")
    for i in range(5):
        ax.add_patch(Rectangle((20 + i, -16.6), 1, 0.25, fc="k" if i % 2 == 0 else "w", ec="k", lw=0.6))
    ax.text(20, -16.9, "0", fontsize=6, ha="center", va="top")
    ax.text(25, -16.9, "5 m", fontsize=6, ha="center", va="top")

    ga = S.poly_area(fp)
    net = sum(S.poly_area(r["poly"]) for r in spec["rooms"])
    ax.text(lx0 + 0.3, ly0 + 3.6,
            f"{spec['meta']['name'].upper()} — FLOOR PLAN\n"
            f"Gross {ga:.1f} m² ({ga * S.SQFT_PER_M2:,.0f} sf) · net rooms {net:.1f} m² · single story\n"
            "Dimensions in meters to outside faces. Exterior walls 0.30, partitions 0.12.\n"
            "Visualization drawing — not for construction.",
            fontsize=8, va="top", color=TXT)

    ax.set_xlim(lx0 - 1.5, lx1 + 1.0)
    ax.set_ylim(ly0 - 1.0, site["street"][1] + 0.6)
    os.makedirs(os.path.dirname(out_base), exist_ok=True)
    # fixed ids and no timestamp, so an unchanged plan gives an unchanged file
    plt.rcParams["svg.hashsalt"] = "floor-plan"
    fig.savefig(out_base + ".svg", bbox_inches="tight", metadata={"Date": None})
    fig.savefig(out_base + ".png", dpi=170, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return ga, net


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default=S.SPEC_PATH)
    ap.add_argument("--out", default=os.path.join(S.ROOT, "plan", "floor_plan"))
    a = ap.parse_args()
    ga, net = draw(S.load_spec(a.spec), a.out)
    print(f"gross {ga:.2f} m2 ({ga * S.SQFT_PER_M2:.0f} sf); net {net:.2f} m2 -> {a.out}.svg/.png")
