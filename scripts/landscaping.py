"""Site and garden: ground, hardscape, procedural multi-trunk trees, grasses, sword ferns,
boulders, steel bed edging, bench, outdoor dining set and context trees.

All plants are generated from code (Poly Haven is blocked on this VM). Prototype plants are built
once and placed as linked duplicates, so Cycles instances them."""
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

import bl_util as U
import materials as M

UP = Vector((0, 0, 1))


# ------------------------------------------------------------------------------------------------
# plant materials
def plant_materials():
    mats = {}

    def leaf(name, cols, transl=(0.55, 0.62, 0.18), mixf=0.35, rough=0.5):
        m, b = M.new(name)
        rnd = b.n("ShaderNodeNewGeometry").outputs["Random Per Island"]
        col = b.ramp(rnd, [(i / (len(cols) - 1), c) for i, c in enumerate(cols)])
        p = b.n("ShaderNodeBsdfPrincipled", Roughness=rough)
        b.link(col, p.inputs["Base Color"])
        p.inputs["Specular IOR Level"].default_value = 0.4
        t = b.n("ShaderNodeBsdfTranslucent")
        tc = b.mix_rgb(0.5, col, transl, blend="MULTIPLY")
        b.link(tc, t.inputs["Color"])
        mix = b.n("ShaderNodeMixShader")
        mix.inputs[0].default_value = mixf
        b.link(p.outputs[0], mix.inputs[1])
        b.link(t.outputs[0], mix.inputs[2])
        b.link(mix.outputs[0], b.out.inputs["Surface"])
        return m

    def blade(name, base, tip, transl=0.35):
        """Colour runs from base to tip along object-space Z (instances keep their own space)."""
        m, b = M.new(name)
        co = b.coords("Object")
        sep = b.n("ShaderNodeSeparateXYZ")
        b.link(co, sep.inputs[0])
        rnd = b.n("ShaderNodeObjectInfo").outputs["Random"]
        h = b.math("DIVIDE", sep.outputs["Z"], 0.9)
        col = b.ramp(h, [(0.0, base), (1.0, tip)])
        col = b.mix_rgb(b.math("MULTIPLY", rnd, 0.35), col, (0.42, 0.38, 0.22))
        p = b.n("ShaderNodeBsdfPrincipled", Roughness=0.55)
        b.link(col, p.inputs["Base Color"])
        t = b.n("ShaderNodeBsdfTranslucent")
        b.link(col, t.inputs["Color"])
        mix = b.n("ShaderNodeMixShader")
        mix.inputs[0].default_value = transl
        b.link(p.outputs[0], mix.inputs[1])
        b.link(t.outputs[0], mix.inputs[2])
        b.link(mix.outputs[0], b.out.inputs["Surface"])
        return m

    mats["leaf_garden"] = leaf("LeafGarden", [(0.10, 0.17, 0.045), (0.16, 0.24, 0.06), (0.22, 0.28, 0.08), (0.30, 0.30, 0.10)])
    mats["leaf_oak"] = leaf("LeafOak", [(0.05, 0.08, 0.03), (0.08, 0.11, 0.04), (0.11, 0.13, 0.05)], mixf=0.2, rough=0.45)
    mats["fern"] = leaf("Fern", [(0.035, 0.09, 0.025), (0.05, 0.12, 0.03), (0.07, 0.15, 0.04)], mixf=0.3, rough=0.4)
    mats["grass"] = blade("GrassBlade", (0.13, 0.17, 0.06), (0.50, 0.44, 0.24))
    mats["grass_plume"] = M.simple("GrassPlume", (0.62, 0.50, 0.30), 0.7)
    mats["meadow"] = blade("MeadowBlade", (0.26, 0.24, 0.12), (0.62, 0.50, 0.28), transl=0.4)
    mats["sedge"] = blade("Sedge", (0.08, 0.13, 0.05), (0.22, 0.27, 0.09))
    # bark: pale, smooth, a little mottled (multi-trunk Arbutus / crape-myrtle feel)
    m, b = M.new("BarkPale")
    pos = b.coords("Object")
    nz = b.n("ShaderNodeTexNoise", Vector=pos, Scale=6.0, Detail=8.0)
    v = b.n("ShaderNodeTexVoronoi", Vector=pos, Scale=14.0)
    col = b.ramp(nz.outputs["Fac"], [(0.35, (0.27, 0.22, 0.18)), (0.55, (0.42, 0.36, 0.29)), (0.7, (0.52, 0.45, 0.37))])
    col = b.mix_rgb(b.math("MULTIPLY", b.math("LESS_THAN", v.outputs["Distance"], 0.25), 0.4), col, (0.55, 0.34, 0.22))
    b.principled(Base_Color=col, Roughness=0.7, Normal=b.bump(nz.outputs["Fac"], 0.4, 0.004))
    mats["bark"] = m
    m, b = M.new("BarkDark")
    pos = b.coords("Object")
    nz = b.n("ShaderNodeTexNoise", Vector=pos, Scale=10.0, Detail=10.0, Distortion=1.5)
    col = b.ramp(nz.outputs["Fac"], [(0.3, (0.06, 0.05, 0.045)), (0.7, (0.20, 0.18, 0.16))])
    b.principled(Base_Color=col, Roughness=0.9, Normal=b.bump(nz.outputs["Fac"], 0.8, 0.01))
    mats["bark_dark"] = m
    m, b = M.new("Granite")
    pos = b.coords("Object")
    nz = b.n("ShaderNodeTexNoise", Vector=pos, Scale=3.0, Detail=10.0)
    sp = b.n("ShaderNodeTexVoronoi", Vector=pos, Scale=60.0)
    col = b.ramp(nz.outputs["Fac"], [(0.3, (0.30, 0.29, 0.27)), (0.7, (0.46, 0.44, 0.41))])
    col = b.mix_rgb(b.math("MULTIPLY", b.math("LESS_THAN", sp.outputs["Distance"], 0.2), 0.5), col, (0.08, 0.08, 0.08))
    b.principled(Base_Color=col, Roughness=0.8, Normal=b.bump(nz.outputs["Fac"], 0.6, 0.02))
    mats["granite"] = m
    mats["steel"] = M.metal("WeatheredSteel", (0.09, 0.07, 0.06), 0.6, 0.6, noise=0.2)
    mats["bench_concrete"] = M.plaster("BenchConcrete", base=(0.55, 0.535, 0.50), rough=0.8, bump=0.1)
    mats["cedar"] = M.oak("WeatheredCedar", light=(0.42, 0.36, 0.30), dark=(0.30, 0.25, 0.20), rough=0.8, axis="X", coord="World")
    mats["teak"] = M.oak("WeatheredTeak", light=(0.50, 0.46, 0.40), dark=(0.36, 0.32, 0.27), rough=0.65)
    return mats


# ------------------------------------------------------------------------------------------------
# mesh helpers
def tube(bm, pts, radii, segs=6, cap=True):
    rings, prev = [], None
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        if prev is None:
            a = UP if abs(t.z) < 0.9 else Vector((1, 0, 0))
            n = t.cross(a).normalized()
        else:
            n = prev - t * prev.dot(t)
            n = n.normalized() if n.length > 1e-6 else t.cross(UP).normalized()
        bv = t.cross(n)
        prev = n
        r = radii[i]
        rings.append([bm.verts.new(p + (n * math.cos(2 * math.pi * k / segs) + bv * math.sin(2 * math.pi * k / segs)) * r)
                      for k in range(segs)])
    for r0, r1 in zip(rings[:-1], rings[1:]):
        for k in range(segs):
            bm.faces.new((r0[k], r0[(k + 1) % segs], r1[(k + 1) % segs], r1[k]))
    if cap:
        bm.faces.new(rings[0][::-1])
        bm.faces.new(rings[-1])


def leaf_poly(bm, m, L, W, fold=0.15):
    pts = [(0, 0, 0), (0.25 * L, 0.5 * W, fold * W), (0.65 * L, 0.45 * W, fold * W), (L, 0, 0),
           (0.65 * L, -0.45 * W, fold * W), (0.25 * L, -0.5 * W, fold * W)]
    bm.faces.new([bm.verts.new(m @ Vector(p)) for p in pts])


def rand_dir(rng, up_bias=0.0):
    return Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1) + up_bias)).normalized()


def rot_to(d):
    return d.to_track_quat("X", "Z").to_matrix().to_4x4()


def finish(name, bm, col, mat, smooth=False):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


# ------------------------------------------------------------------------------------------------
# trees
def make_tree(name, pos, ground, height, spread, trunks, seed, col, pm, style="garden", obstacles=()):
    """Multi-trunk tree grown inside an ellipsoidal crown envelope.
    obstacles: [(x0, y0, x1, y1, ztop)] boxes that branches steer around (garden walls)."""
    rng = random.Random(seed)
    wood = bmesh.new()
    spots = []
    garden = style == "garden"
    center = Vector((pos[0], pos[1], ground))
    trunk_r = 0.075 if garden else 0.22
    max_depth = 3
    step = 0.2 if garden else 0.45
    rx = spread / 2
    z_lo = ground + (2.1 if garden else 2.4)
    zc = (z_lo + ground + height) / 2
    rz = (ground + height - z_lo) / 2
    crown_c = Vector((center.x, center.y, zc))

    def env(p):
        return ((p.x - center.x) / rx) ** 2 + ((p.y - center.y) / rx) ** 2 + ((p.z - zc) / rz) ** 2

    def grow(p0, d, length, radius, depth):
        segs = max(2, int(length / step))
        pts, rad = [p0.copy()], [radius]
        dr = d.copy()
        for i in range(1, segs + 1):
            outward = pts[-1] - center
            outward.z = 0
            outward = outward.normalized() if outward.length > 1e-3 else Vector((0, 0, 0))
            wiggle = Vector((rng.gauss(0, 0.12), rng.gauss(0, 0.12), rng.gauss(0, 0.05)))
            dr = (dr + wiggle + UP * (0.05 if depth == 0 else 0.02) + outward * 0.02 * depth).normalized()
            p_new = pts[-1] + dr * (length / segs)
            if depth >= 1 and env(p_new) > 0.9:
                dr = (dr + (crown_c - pts[-1]).normalized() * 1.3).normalized()
                p_new = pts[-1] + dr * (length / segs)
                if env(p_new) > 1.05:
                    break
            for (ox0, oy0, ox1, oy1, oz) in obstacles:
                m = 0.18
                if ox0 - m < p_new.x < ox1 + m and oy0 - m < p_new.y < oy1 + m and p_new.z < oz + 0.25:
                    cx, cy = (ox0 + ox1) / 2, (oy0 + oy1) / 2
                    away = Vector((0.0, 0.0, 0.0))
                    if (ox1 - ox0) < (oy1 - oy0):
                        away.x = 1.0 if pts[-1].x > cx else -1.0
                    else:
                        away.y = 1.0 if pts[-1].y > cy else -1.0
                    dr = (away * 0.8 + UP).normalized()
                    p_new = pts[-1] + dr * (length / segs)
            pts.append(p_new)
            rad.append(max(0.004, radius * (1 - 0.65 * i / segs)))
        if len(pts) < 2:
            return
        tube(wood, pts, rad, segs=7 if depth == 0 else 5 if depth == 1 else 4)
        if depth >= 1:
            spots.extend(pts[1:])
        if depth < max_depth:
            n_child = rng.randint(3, 4) if depth == 0 else (rng.randint(2, 3) if depth == 1 else rng.randint(2, 3))
            for _ in range(n_child):
                t = rng.uniform(0.62, 0.95) if depth == 0 else rng.uniform(0.3, 0.95)
                i = min(len(pts) - 2, int(t * (len(pts) - 1)))
                base = pts[i]
                outward = base - center
                outward.z = 0
                outward = outward.normalized() if outward.length > 1e-3 else rand_dir(rng)
                az = rng.uniform(0, 2 * math.pi)
                side = Vector((math.cos(az), math.sin(az), 0))
                cd = (dr * 0.5 + outward * 0.5 + side * 0.5 + UP * rng.uniform(0.2, 0.6)).normalized()
                f = rng.uniform(0.6, 0.75) if depth == 0 else rng.uniform(0.45, 0.6)
                grow(base, cd, length * f, rad[i] * 0.6, depth + 1)

    for i in range(trunks):
        ang = 2 * math.pi * i / trunks + rng.uniform(-0.5, 0.5)
        hd = Vector((math.cos(ang), math.sin(ang), 0))
        lean = rng.uniform(0.14, 0.32) if garden else rng.uniform(0.05, 0.2)
        d = (hd * math.sin(lean) + UP * math.cos(lean)).normalized()
        p0 = center + hd * rng.uniform(0.04, 0.16) - UP * 0.12
        grow(p0, d, height * rng.uniform(0.5, 0.6), trunk_r * rng.uniform(0.8, 1.15), 0)

    trunk_ob = finish(f"{name}_wood", wood, col, pm["bark"] if garden else pm["bark_dark"], smooth=True)
    U.tag(trunk_ob, "tree", support="ground", sink_ok=0.2)

    # Fill the crown: sample cluster centres inside the envelope, keep those near the skeleton,
    # and join each to its nearest branch point with a thin twig so nothing floats.
    from mathutils.kdtree import KDTree
    kd = KDTree(len(spots))
    for i, sp in enumerate(spots):
        kd.insert(sp, i)
    kd.balance()
    if garden:
        n_clusters, n_leaf, cr, L, W, dmax = 340, 58, 0.3, 0.075, 0.034, 0.75
    else:
        n_clusters, n_leaf, cr, L, W, dmax = 380, 55, 0.75, 0.2, 0.11, 1.8
    twigs = bmesh.new()
    leaves = bmesh.new()
    made, tries = 0, 0
    while made < n_clusters and tries < n_clusters * 30:
        tries += 1
        u = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)))
        if u.length > 1:
            continue
        c = Vector((center.x + u.x * rx, center.y + u.y * rx, zc + u.z * rz))
        near, _, dist = kd.find(c)
        if dist > dmax:
            continue
        made += 1
        if dist > 0.12:
            tube(twigs, [near, near.lerp(c, 0.5) + Vector((0, 0, 0.04)), c], [0.008 if garden else 0.02, 0.005, 0.003],
                 segs=3, cap=False)
        for _ in range(n_leaf):
            p = c + rand_dir(rng, 0.25) * cr * rng.random() ** 0.5
            if p.z < z_lo - 0.15:
                continue
            if any(ox0 - 0.12 < p.x < ox1 + 0.12 and oy0 - 0.12 < p.y < oy1 + 0.12 and p.z < oz + 0.15
                   for (ox0, oy0, ox1, oy1, oz) in obstacles):
                continue
            m = Matrix.Translation(p) @ rot_to(rand_dir(rng, 0.6)) @ Matrix.Rotation(rng.uniform(0, 6.28), 4, "X")
            s_ = rng.uniform(0.75, 1.25)
            leaf_poly(leaves, m, L * s_, W * s_)
    tw = finish(f"{name}_twigs", twigs, col, pm["bark"] if garden else pm["bark_dark"], smooth=True)
    trunk_ob = U.join([trunk_ob, tw], trunk_ob.name)
    leaf_ob = finish(f"{name}_leaves", leaves, col, pm["leaf_garden"] if garden else pm["leaf_oak"])
    U.tag(leaf_ob, "tree_canopy")
    return trunk_ob, leaf_ob


# ------------------------------------------------------------------------------------------------
# grasses, ferns, boulders
def make_grass_proto(name, rng, col, mat, plume_mat=None, height=0.8, blades=45, spread=0.5, droop=0.35,
                     width=0.007, plumes=0):
    bm = bmesh.new()
    for _ in range(blades):
        az = rng.uniform(0, 2 * math.pi)
        tilt = rng.uniform(0.05, spread)
        Lb = height * rng.uniform(0.6, 1.1)
        hd = Vector((math.cos(az), math.sin(az), 0))
        side = Vector((-hd.y, hd.x, 0))
        base = hd * rng.uniform(0, 0.06)
        segs = 6
        verts = []
        for i in range(segs + 1):
            t = i / segs
            p = base + hd * (math.sin(tilt) * Lb * t + droop * Lb * t * t * tilt) + \
                UP * (math.cos(tilt) * Lb * t - droop * Lb * t * t * tilt * 0.8)
            w = width * (1 - t) ** 0.8
            verts.append((bm.verts.new(p + side * w), bm.verts.new(p - side * w)))
        for (a0, b0), (a1, b1) in zip(verts[:-1], verts[1:]):
            bm.faces.new((a0, b0, b1, a1))
    ob = finish(name, bm, col, mat)
    if plumes and plume_mat is not None:
        pb = bmesh.new()
        for _ in range(plumes):
            az = rng.uniform(0, 2 * math.pi)
            tilt = rng.uniform(0.0, 0.18)
            hd = Vector((math.cos(az), math.sin(az), 0))
            d = (hd * math.sin(tilt) + UP * math.cos(tilt)).normalized()
            top = height * rng.uniform(1.15, 1.45)
            tube(pb, [Vector((0, 0, 0)), d * (top * 0.75)], [0.0025, 0.002], segs=3, cap=False)
            tube(pb, [d * (top * 0.72), d * (top * 0.86), d * top], [0.006, 0.009, 0.002], segs=4)
        pob = finish(name + "_plume", pb, col, plume_mat, smooth=True)
        ob = U.join([ob, pob], name)
    return ob


def make_fern_proto(name, rng, col, mat, fronds=12, L=0.75):
    bm = bmesh.new()
    for f in range(fronds):
        az = 2 * math.pi * f / fronds + rng.uniform(-0.25, 0.25)
        hd = Vector((math.cos(az), math.sin(az), 0))
        side = Vector((-hd.y, hd.x, 0))
        a = rng.uniform(0.45, 1.0)
        Lf = L * rng.uniform(0.75, 1.1)
        droop = rng.uniform(0.25, 0.5)
        n = 22

        def rach(t):
            return hd * (math.sin(a) * Lf * t) + UP * (math.cos(a) * Lf * t - droop * Lf * t * t)

        for i in range(2, n):
            t = i / n
            p = rach(t)
            tang = (rach(min(1, t + 0.02)) - rach(max(0, t - 0.02))).normalized()
            pl = 0.085 * math.sin(math.pi * min(1.0, t * 1.1)) ** 0.6 + 0.012
            pw = 0.016 * (1 - 0.6 * t)
            for sgn in (1, -1):
                out = (side * sgn * 0.92 + tang * 0.38).normalized()
                q2 = p + out * pl - UP * 0.01
                mid = p + out * pl * 0.45
                nrm = out.cross(tang).normalized()
                w = tang * pw * 0.5
                bm.faces.new([bm.verts.new(p - w), bm.verts.new(mid - w * 1.2 + nrm * 0.004), bm.verts.new(q2),
                              bm.verts.new(mid + w * 1.2 + nrm * 0.004), bm.verts.new(p + w)])
        pts = [rach(i / 10) for i in range(11)]
        tube(bm, pts, [0.004 * (1 - 0.8 * i / 10) for i in range(11)], segs=3, cap=False)
    return finish(name, bm, col, mat)


def make_boulder(name, size, seed, col, mat):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=0.5)
    rng = random.Random(seed)
    off = Vector((rng.uniform(0, 50), rng.uniform(0, 50), rng.uniform(0, 50)))
    for v in bm.verts:
        n = noise.noise(v.co * 2.2 + off) * 0.18 + noise.noise(v.co * 6 + off) * 0.05
        v.co = v.co * (1 + n)
        v.co.x *= size * 1.15
        v.co.y *= size * 0.9
        v.co.z *= size * 0.62
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return finish(name, bm, col, mat, smooth=True)


def poisson_rect(rng, rect, density, min_d, avoid=()):
    x0, y0, x1, y1 = rect
    if x1 <= x0 or y1 <= y0:
        return []
    n_target = int((x1 - x0) * (y1 - y0) * density)
    pts, tries = [], 0
    while len(pts) < n_target and tries < n_target * 40:
        tries += 1
        p = (rng.uniform(x0, x1), rng.uniform(y0, y1))
        if any((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 < min_d ** 2 for q in pts):
            continue
        if any((p[0] - a[0]) ** 2 + (p[1] - a[1]) ** 2 < a[2] ** 2 for a in avoid):
            continue
        pts.append(p)
    return pts


def dup(proto, name, col, loc, rot_z, scale):
    ob = bpy.data.objects.new(name, proto.data)
    col.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (0, 0, rot_z)
    ob.scale = (scale, scale, scale)
    for k, v in proto.items():
        ob[k] = v
    return ob


def _touches(r, rects, pad=0.02):
    return any(r[0] < w[2] + pad and w[0] - pad < r[2] and r[1] < w[3] + pad and w[1] - pad < r[3] for w in rects)


# ------------------------------------------------------------------------------------------------
def build_ground(spec, mats, col):
    site = spec["site"]
    gz = site["ground_z"]
    g = U.box("Ground", -2000, -2000, gz - 6.0, 2000, 2000, gz, col, mats["ground"])  # reaches the horizon  # deep: solid poché in elevations
    U.tag(g, "ground")
    st = site["street"]
    s = U.box("Street", st[0], st[1], gz - 0.1, st[2], st[3], gz + 0.005, col, mats["asphalt"])
    U.tag(s, "surface")
    sw = site["sidewalk"]
    w = U.box("Sidewalk", sw[0], sw[1], gz - 0.1, sw[2], sw[3], gz + 0.04, col, mats["sidewalk"])
    U.tag(w, "surface")
    for srf in site["surfaces"]:
        mat = mats["paver"] if srf["material"] == "concrete_paver" else mats["gravel"]
        ob = U.prism(f"Surface_{srf['id']}", srf["poly"], gz - 0.12, srf["top"], col, mat)
        U.tag(ob, "surface")
    gr = U.prism("GardenGravel", site["garden_area"], gz - 0.1, site["gravel_top"], col, mats["gravel"])
    U.tag(gr, "surface")


def build_beds(spec, mats, pm, col):
    site = spec["site"]
    gz = site["ground_z"]
    walls = [g["rect"] for g in site["garden_walls"]] + [w["rect"] for w in spec["walls"] if w["kind"] == "exterior"]
    beds = site["planting_beds"]
    for b in beds:
        x0, y0, x1, y1 = b["rect"]
        soil_mat = mats["ground"] if b["id"].startswith("front") else mats["soil"]
        soil = U.box(f"Bed_{b['id']}", x0, y0, gz - 0.1, x1, y1, b["top"], col, soil_mat)
        U.tag(soil, "bed_soil")
        if b["id"].startswith("front"):
            continue
        t, top, bot = 0.006, site["gravel_top"] + 0.03, gz - 0.12
        others = [o["rect"] for o in beds if o is not b]
        edges = []
        sides = [(x0, y0, x1, y0 + t, (0, -1)), (x0, y1 - t, x1, y1, (0, 1)),
                 (x0, y0, x0 + t, y1, (-1, 0)), (x1 - t, y0, x1, y1, (1, 0))]
        for k, (a, bb, c, d, (nx, ny)) in enumerate(sides):
            if _touches((a, bb, c, d), walls):
                continue
            mx, my = (a + c) / 2 + nx * 0.05, (bb + d) / 2 + ny * 0.05
            if any(o[0] <= mx <= o[2] and o[1] <= my <= o[3] for o in others):
                continue
            edges.append(U.box(f"edge_{b['id']}_{k}", a, bb, bot, c, d, top, col, pm["steel"]))
        if edges:
            U.tag(U.join(edges, f"Edging_{b['id']}"), "edging")


def build_plants(spec, mats, pm, col, proto_col):
    site = spec["site"]
    rng = random.Random(1234)
    protos = {
        "grass": [make_grass_proto(f"proto_grass{i}", random.Random(10 + i), proto_col, pm["grass"], pm["grass_plume"],
                                   height=rng.uniform(0.55, 0.75), blades=55, spread=0.35, droop=0.3, plumes=9)
                  for i in range(4)],
        "fern": [make_fern_proto(f"proto_fern{i}", random.Random(20 + i), proto_col, pm["fern"]) for i in range(4)],
        "meadow": [make_grass_proto(f"proto_meadow{i}", random.Random(30 + i), proto_col, pm["meadow"], pm["grass_plume"],
                                    height=0.42, blades=60, spread=0.85, droop=0.55, width=0.0045, plumes=i % 2)
                   for i in range(4)],
        "sedge": [make_grass_proto(f"proto_sedge{i}", random.Random(40 + i), proto_col, pm["sedge"],
                                   height=0.28, blades=45, spread=0.9, droop=0.6, width=0.005) for i in range(3)],
    }
    radius = {}
    for lst in protos.values():
        for p in lst:
            p.hide_render = True
            p.hide_viewport = True
            radius[p.name] = max(math.hypot(v.co.x, v.co.y) for v in p.data.vertices)
    walls = [g["rect"] for g in site["garden_walls"]] + [w["rect"] for w in spec["walls"] if w["kind"] == "exterior"]
    avoid = [(t["pos"][0], t["pos"][1], 0.55) for t in site["trees"]]
    avoid += [(b["pos"][0], b["pos"][1], b["size"] * 0.75) for b in site.get("boulders", [])]
    count = 0
    for b in site["planting_beds"]:
        x0, y0, x1, y1 = b["rect"]
        # plants keep clear of walls so fronds and blades don't clip through plaster
        def ins(r):
            return 0.62 if _touches(r, walls, 0.05) else 0.25
        rect = (x0 + ins((x0, y0, x0 + 0.01, y1)), y0 + ins((x0, y0, x1, y0 + 0.01)),
                x1 - ins((x1 - 0.01, y0, x1, y1)), y1 - ins((x0, y1 - 0.01, x1, y1)))
        is_meadow = b["id"].startswith("front")
        pts = poisson_rect(rng, rect, b["density"], 0.24 if is_meadow else 0.2, avoid)
        mix = b["mix"]
        for (px, py) in pts:
            d_wall = min(min(max(w[0] - px, px - w[2], w[1] - py, py - w[3], 0) for w in walls), 9)
            shade = d_wall < 1.0
            if is_meadow:
                kind = "meadow" if rng.random() > 0.15 else "sedge"
            elif rng.random() < mix.get("fern", 0) * (1.5 if shade else 0.7):
                kind = "fern"
            elif rng.random() < 0.38:
                kind = "sedge"
            else:
                kind = "grass"
            proto = rng.choice(protos[kind])
            sc = rng.uniform(0.8, 1.2) if kind != "fern" else rng.uniform(0.85, 1.2)
            if d_wall < radius[proto.name] * sc + 0.03:
                sc = (d_wall - 0.03) / radius[proto.name]
                if sc < 0.6:
                    continue
            ob = dup(proto, f"Plant_{b['id']}_{count}", col, (px, py, b["top"] - 0.02), rng.uniform(0, 6.28), sc)
            U.tag(ob, "plant", support="ground", sink_ok=0.05)
            count += 1
    return count


def build_trees(spec, pm, col):
    site = spec["site"]
    for t in site["trees"]:
        bed = next((b for b in site["planting_beds"]
                    if b["rect"][0] <= t["pos"][0] <= b["rect"][2] and b["rect"][1] <= t["pos"][1] <= b["rect"][3]), None)
        ground = bed["top"] if bed else site["ground_z"]
        obstacles = [(*g["rect"], g["height"]) for g in site["garden_walls"]]
        make_tree(f"Tree_{t['id']}", t["pos"], ground, t["height"], t["spread"], t["trunks"], t["seed"], col, pm,
                  obstacles=obstacles)


def build_context_trees(spec, pm, col, proto_col):
    site = spec["site"]
    ct = site["context_trees"]
    rng = random.Random(ct["seed"])
    protos = []
    for i in range(3):
        tr, lv = make_tree(f"proto_oak{i}", (0, 0), 0.0, rng.uniform(8, 10), rng.uniform(9, 12), rng.randint(1, 2),
                           100 + i, proto_col, pm, style="oak")
        for o in (tr, lv):
            o.hide_render = o.hide_viewport = True
        protos.append((tr, lv))
    lot = site["lot"]
    placed = []
    # the main ring, then optional extra bands (own seeds, so adding a band never moves the ring)
    for band in [ct] + ct.get("bands", []):
        brng = rng if band is ct else random.Random(band["seed"])
        rx0, ry0, rx1, ry1 = band["ring"]
        target = len(placed) + band["count"]
        tries = 0
        while len(placed) < target and tries < 4000:
            tries += 1
            x, y = brng.uniform(rx0, rx1), brng.uniform(ry0, ry1)
            if lot[0] - 2 < x < lot[2] + 2 and lot[1] - 2 < y < lot[3] + 1:
                continue
            if site["sidewalk"][1] - 1 < y < site["street"][3] + 2:
                continue
            if any((x - a) ** 2 + (y - b) ** 2 < band.get("min_d", 7.5) ** 2 for a, b in placed):
                continue
            placed.append((x, y))
            tr, lv = brng.choice(protos)
            rz, s = brng.uniform(0, 6.28), brng.uniform(0.8, 1.25)
            for src, suffix in ((tr, "wood"), (lv, "leaves")):
                ob = dup(src, f"CtxTree_{len(placed)}_{suffix}", col, (x, y, site["ground_z"]), rz, s)
                U.tag(ob, "context_tree", sink_ok=0.4)


def build_boulders(spec, pm, col):
    site = spec["site"]
    for b in site.get("boulders", []):
        ob = make_boulder(f"Boulder_{b['id']}", b["size"], b["seed"], col, pm["granite"])
        bed = next((bd for bd in site["planting_beds"]
                    if bd["rect"][0] <= b["pos"][0] <= bd["rect"][2] and bd["rect"][1] <= b["pos"][1] <= bd["rect"][3]), None)
        top = bed["top"] if bed else site["gravel_top"]
        ob.location = (b["pos"][0], b["pos"][1], top + b["size"] * 0.62 * 0.5 * 0.35)
        ob.rotation_euler = (0, 0, b["seed"] * 1.3)
        U.tag(ob, "boulder", support="ground", sink_ok=0.5)


# ------------------------------------------------------------------------------------------------
# outdoor furniture
def chair(name, col, mat, x, y, z, rot):
    """Slatted teak dining chair; local +y is the back."""
    parts = []
    W, D, sh = 0.48, 0.52, 0.45
    for (cx, cy) in ((-W / 2 + 0.02, -D / 2 + 0.02), (W / 2 - 0.02, -D / 2 + 0.02),
                     (-W / 2 + 0.02, D / 2 - 0.02), (W / 2 - 0.02, D / 2 - 0.02)):
        h = sh if cy < 0 else 0.82
        parts.append(U.box("leg", cx - 0.018, cy - 0.018, 0, cx + 0.018, cy + 0.018, h, col))
    for i in range(5):
        y0 = -D / 2 + 0.03 + i * 0.094
        parts.append(U.box("slat", -W / 2 + 0.04, y0, sh - 0.025, W / 2 - 0.04, y0 + 0.08, sh, col))
    for i in range(3):
        z0 = 0.58 + i * 0.075
        parts.append(U.box("bslat", -W / 2 + 0.04, D / 2 - 0.045, z0, W / 2 - 0.04, D / 2 - 0.02, z0 + 0.055, col))
    parts.append(U.box("rail", -W / 2 + 0.04, -D / 2 + 0.005, sh - 0.07, W / 2 - 0.04, -D / 2 + 0.035, sh - 0.025, col))
    ob = U.join(parts, name)
    ob.data.materials.clear()
    ob.data.materials.append(mat)
    ob.location = (x, y, z)
    ob.rotation_euler = (0, 0, rot)
    return ob


def build_outdoor(spec, mats, pm, col):
    site = spec["site"]
    for it in site.get("outdoor", []):
        if it["type"] == "bench":
            x, y = it["pos"]
            L, D, H = it["size"]
            z0 = site["gravel_top"]
            legs = []
            for i, sx in enumerate((-L / 2 + 0.45, L / 2 - 0.45)):
                lg = U.box(f"BenchLeg_{i}", x + sx - 0.18, y - D / 2 + 0.03, z0 - 0.04, x + sx + 0.18, y + D / 2 - 0.03,
                           z0 + H - 0.06, col, pm["bench_concrete"])
                U.tag(lg, "outdoor", support="ground", sink_ok=0.05)
                legs.append(lg)
            top = U.box("BenchTop", x - L / 2, y - D / 2, z0 + H - 0.06, x + L / 2, y + D / 2, z0 + H, col, mats["oak_exterior"])
            U.tag(top, "outdoor", allow=",".join(lg.name for lg in legs))
        elif it["type"] == "outdoor_table":
            x, y = it["pos"]
            L, D, H = it["size"]
            z0 = -0.02
            parts = [U.box("ttop", x - L / 2, y - D / 2, z0 + H - 0.04, x + L / 2, y + D / 2, z0 + H, col)]
            for sx in (-L / 2 + 0.12, L / 2 - 0.12):
                parts.append(U.box("tleg", x + sx - 0.03, y - D / 2 + 0.08, z0, x + sx + 0.03, y + D / 2 - 0.08, z0 + H - 0.04, col))
            parts.append(U.box("tbeam", x - L / 2 + 0.15, y - 0.03, z0 + H - 0.12, x + L / 2 - 0.15, y + 0.03, z0 + H - 0.04, col))
            t = U.join(parts, "OutdoorTable")
            t.data.materials.clear()
            t.data.materials.append(pm["teak"])
            U.tag(t, "outdoor", support="ground")
            per = it.get("chairs", 6) // 2
            for i in range(per):
                cx = x + (i - (per - 1) / 2) * 0.66
                for side, rot, tag in ((-1, math.pi, "s"), (1, 0.0, "n")):
                    c = chair(f"OutdoorChair_{tag}{i}", col, pm["teak"], cx, y + side * (D / 2 + 0.12), z0, rot)
                    U.tag(c, "outdoor", support="ground")
        elif it["type"] == "stepping_pads":
            sx, sy = it["size"]
            z = site["gravel_top"]
            pads = [U.box(f"pad{i}", px - sx / 2, py - sy / 2, z - 0.06, px + sx / 2, py + sy / 2, z + 0.015, col)
                    for i, (px, py) in enumerate(it["pts"])]
            ob = U.join(pads, "SteppingPads")
            ob.data.materials.clear()
            ob.data.materials.append(mats["paver"])
            U.tag(ob, "surface")


def build_fences(spec, mats, pm, col):
    """Horizontal-slat cedar fences on the side and rear lot lines (front yard stays open)."""
    site = spec["site"]
    gz = site["ground_z"]
    for f in site.get("fences", []):
        (xa, ya), (xb, yb) = f["a"], f["b"]
        H, slat, gap, t = f.get("height", 1.8), 0.14, 0.02, 0.02
        horiz = abs(yb - ya) < 1e-6
        parts = []
        z = 0.08
        while z + slat <= H:
            if horiz:
                parts.append(U.box("s", min(xa, xb), ya - t / 2, gz + z, max(xa, xb), ya + t / 2, gz + z + slat, col))
            else:
                parts.append(U.box("s", xa - t / 2, min(ya, yb), gz + z, xa + t / 2, max(ya, yb), gz + z + slat, col))
            z += slat + gap
        L = abs(xb - xa) + abs(yb - ya)
        n = max(1, int(L / 2.4))
        for i in range(n + 1):
            u = i / n
            px, py = xa + (xb - xa) * u, ya + (yb - ya) * u
            off = (0, 0.05) if horiz else (0.05, 0)
            parts.append(U.box("p", px - 0.045 + off[0], py - 0.045 + off[1], gz - 0.3, px + 0.045 + off[0], py + 0.045 + off[1], gz + H, col))
        ob = U.join(parts, f"Fence_{f['id']}")
        ob.data.materials.clear()
        ob.data.materials.append(pm["cedar"])
        U.tag(ob, "fence")


def build(spec, mats):
    col = U.collection("Site")
    pcol = U.collection("Plants")
    tcol = U.collection("Trees")
    proto = U.collection("Prototypes")
    pm = plant_materials()
    for k, v in pm.items():
        mats.setdefault(k, v)
    build_ground(spec, mats, col)
    build_beds(spec, mats, pm, col)
    build_trees(spec, pm, tcol)
    build_boulders(spec, pm, col)
    build_outdoor(spec, mats, pm, col)
    n = build_plants(spec, mats, pm, pcol, proto)
    build_context_trees(spec, pm, tcol, proto)
    build_fences(spec, mats, pm, col)
    print(f"landscaping: {n} plants")
