"""Interior furnishing built from spec['furniture'] and spec['lights'].

Every piece is modelled in a local frame: origin at the centre of its footprint on the floor, width
along x, depth along y, front facing -y. The spec gives pos (x, y) and rot (degrees, CCW). Small
objects that sit on a piece (books, lamps, bowls) are separate 'decor' or 'lamp' objects sharing the
piece's transform, so the geometry check can test their support separately.

Lights: lamps, pendants, recessed downlights and soffit downlights carry a light object tagged
hv_light_on=<watts> and emissive materials with a 'glow' value node. set_interior_lights(on)
switches all of them; they stay hidden for golden-hour renders."""
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

import bl_util as U
import landscaping as L
import lighting
import materials as M

UP = Vector((0, 0, 1))


# ------------------------------------------------------------------------------------------------
# geometry accumulator
class Part:
    """Collects closed pieces in local coordinates, with a material per piece."""

    def __init__(self, name):
        self.name = name
        self.V, self.F, self.FM, self.S, self.G = [], [], [], [], []
        self.mats = []

    def _slot(self, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        return self.mats.index(mat)

    def add_bm(self, bm, mat, smooth=False, m=None, g=None):
        """g: wood-grain direction of this piece in local coords (stored per face as the "grain"
        attribute, read by the oak shader). Default: the longest side of the piece."""
        if g is not None and m is not None:
            g = m.to_3x3() @ Vector(g)
        if m is not None:
            bm.transform(m)
        if g is None:
            lo = [min(v.co[i] for v in bm.verts) for i in range(3)]
            ext = [max(v.co[i] for v in bm.verts) - lo[i] for i in range(3)]
            g = Vector([1.0 if i == ext.index(max(ext)) else 0.0 for i in range(3)])
        g = Vector(g).normalized()
        bm.verts.index_update()
        base = len(self.V)
        self.V.extend(tuple(v.co) for v in bm.verts)
        s = self._slot(mat)
        for f in bm.faces:
            self.F.append([base + v.index for v in f.verts])
            self.FM.append(s)
            self.S.append(smooth)
            self.G.append(tuple(g))
        bm.free()
        return self

    def box(self, x0, y0, z0, x1, y1, z1, mat, r=0.0, seg=2, m=None):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        sx, sy, sz = x1 - x0, y1 - y0, z1 - z0
        for v in bm.verts:
            v.co = Vector(((v.co.x + 0.5) * sx + x0, (v.co.y + 0.5) * sy + y0, (v.co.z + 0.5) * sz + z0))
        if r > 0:
            r = min(r, 0.45 * min(sx, sy, sz))
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=r, segments=seg, profile=0.5,
                            affect="EDGES", clamp_overlap=True)
        ext = [abs(sx), abs(sy), abs(sz)]
        g = [1.0 if i == ext.index(max(ext)) else 0.0 for i in range(3)]
        return self.add_bm(bm, mat, r > 0, m, g)

    def cbox(self, c, size, mat, r=0.0, seg=2, rot=(0, 0, 0)):
        """Box of `size` centred on c, rotated by rot (degrees, XYZ) about its centre."""
        sx, sy, sz = size
        m = (Matrix.Translation(Vector(c)) @
             Matrix.Rotation(math.radians(rot[2]), 4, "Z") @
             Matrix.Rotation(math.radians(rot[1]), 4, "Y") @
             Matrix.Rotation(math.radians(rot[0]), 4, "X"))
        return self.box(-sx / 2, -sy / 2, -sz / 2, sx / 2, sy / 2, sz / 2, mat, r, seg, m)

    def cyl(self, cx, cy, z0, z1, r, mat, seg=24, r_top=None, cap=True, m=None):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=cap, cap_tris=False, segments=seg, radius1=r,
                              radius2=r if r_top is None else r_top, depth=z1 - z0)
        for v in bm.verts:
            v.co += Vector((cx, cy, (z0 + z1) / 2))
        return self.add_bm(bm, mat, True, m, (0.0, 0.0, 1.0))

    def sphere(self, c, r, mat, seg=24, rings=12, scale=(1, 1, 1)):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=r)
        for v in bm.verts:
            v.co = Vector((v.co.x * scale[0] + c[0], v.co.y * scale[1] + c[1], v.co.z * scale[2] + c[2]))
        return self.add_bm(bm, mat, True)

    def lathe(self, cx, cy, z0, prof, mat, seg=28):
        """Solid of revolution. prof: [(r, dz)] from bottom to top; r=0 ends are closed with fans."""
        bm = bmesh.new()
        rings = []
        for r, dz in prof:
            if r <= 1e-6:
                rings.append([bm.verts.new((cx, cy, z0 + dz))])
            else:
                rings.append([bm.verts.new((cx + r * math.cos(2 * math.pi * k / seg),
                                            cy + r * math.sin(2 * math.pi * k / seg), z0 + dz))
                              for k in range(seg)])
        for a, b in zip(rings[:-1], rings[1:]):
            if len(a) == 1 and len(b) == 1:
                continue
            if len(a) == 1:
                for k in range(seg):
                    bm.faces.new((a[0], b[(k + 1) % seg], b[k]))
            elif len(b) == 1:
                for k in range(seg):
                    bm.faces.new((a[k], a[(k + 1) % seg], b[0]))
            else:
                for k in range(seg):
                    bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))
        if len(rings[0]) > 1:
            bm.faces.new(rings[0][::-1])
        if len(rings[-1]) > 1:
            bm.faces.new(rings[-1])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        return self.add_bm(bm, mat, True)

    def tube(self, pts, radii, mat, segs=8):
        bm = bmesh.new()
        L.tube(bm, [Vector(p) for p in pts], radii if isinstance(radii, (list, tuple)) else [radii] * len(pts), segs)
        return self.add_bm(bm, mat, True, g=Vector(pts[-1]) - Vector(pts[0]))

    def empty(self):
        return not self.F

    def obj(self, col, loc, rot):
        me = bpy.data.meshes.new(self.name)
        me.from_pydata(self.V, [], self.F)
        for mt in self.mats:
            me.materials.append(mt)
        me.polygons.foreach_set("material_index", self.FM)
        me.polygons.foreach_set("use_smooth", self.S)
        ga = me.attributes.new("grain", "FLOAT_VECTOR", "FACE")
        ga.data.foreach_set("vector", [c for g in self.G for c in g])
        me.update()
        if hasattr(me, "set_sharp_from_angle"):
            me.set_sharp_from_angle(angle=math.radians(40))
        ob = bpy.data.objects.new(self.name, me)
        col.objects.link(ob)
        ob.location = (loc[0], loc[1], loc[2] if len(loc) > 2 else 0.0)
        ob.rotation_euler = (0, 0, math.radians(rot))
        return ob


def leaf_mesh(bm, m, Lh, W, fold=0.2, curl=0.15, n=6, tip=0.7):
    """A leaf blade along +x with a folded midrib and drooping tip."""
    rows = []
    for i in range(n + 1):
        t = i / n
        w = 0.5 * W * max(0.0, math.sin(math.pi * t)) ** tip
        z = -curl * Lh * t * t
        rows.append([bm.verts.new(m @ Vector(p)) for p in
                     ((t * Lh, -w, z + fold * w), (t * Lh, 0.0, z), (t * Lh, w, z + fold * w))])
    for a, b in zip(rows[:-1], rows[1:]):
        for k in range(2):
            bm.faces.new((a[k], a[k + 1], b[k + 1], b[k]))


# ------------------------------------------------------------------------------------------------
# materials
def _glow(b, mat, on):
    v = b.n("ShaderNodeValue")
    v.name = v.label = "glow"
    v.outputs[0].default_value = 0.0
    mat["hv_glow_on"] = on
    return v.outputs[0]


def fabric(name, col, rough=0.9, sheen=0.4, weave=700.0, bump=0.3):
    m, b = M.new(name)
    co = b.coords("Object")
    n1 = b.n("ShaderNodeTexNoise", Vector=co, Scale=weave, Detail=2.0)
    n2 = b.n("ShaderNodeTexNoise", Vector=co, Scale=7.0, Detail=3.0)
    c = b.mix_rgb(b.math("MULTIPLY", n2.outputs["Fac"], 0.25), col, tuple(v * 0.8 for v in col))
    b.principled(Base_Color=c, Roughness=rough, Sheen_Weight=sheen, Sheen_Roughness=0.45,
                 Normal=b.bump(n1.outputs["Fac"], bump, 0.002))
    return m


def leather(name, col):
    m, b = M.new(name)
    co = b.coords("Object")
    v = b.n("ShaderNodeTexVoronoi", Vector=co, Scale=300.0)
    n = b.n("ShaderNodeTexNoise", Vector=co, Scale=5.0, Detail=5.0)
    c = b.mix_rgb(b.math("MULTIPLY", n.outputs["Fac"], 0.45), col, tuple(v * 0.65 for v in col))
    b.principled(Base_Color=c, Roughness=b.math("ADD", 0.36, b.math("MULTIPLY", n.outputs["Fac"], 0.15)),
                 Normal=b.bump(v.outputs["Distance"], 0.12, 0.001), Coat_Weight=0.2, Coat_Roughness=0.35)
    return m


def rug_mat(name, field, border, sx, sy):
    m, b = M.new(name)
    co = b.coords("Object")
    sep = b.n("ShaderNodeSeparateXYZ")
    b.link(co, sep.inputs[0])
    dx = b.math("SUBTRACT", sx / 2, b.math("ABSOLUTE", sep.outputs["X"]))
    dy = b.math("SUBTRACT", sy / 2, b.math("ABSOLUTE", sep.outputs["Y"]))
    d = b.math("MINIMUM", dx, dy)
    band = b.math("MULTIPLY", b.math("GREATER_THAN", d, 0.10), b.math("LESS_THAN", d, 0.16))
    edge = b.math("LESS_THAN", d, 0.035)
    pile = b.n("ShaderNodeTexNoise", Vector=co, Scale=420.0, Detail=3.0)
    heather = b.n("ShaderNodeTexNoise", Vector=co, Scale=60.0, Detail=4.0)
    c = b.mix_rgb(b.math("MULTIPLY", heather.outputs["Fac"], 0.5), field, tuple(v * 0.82 for v in field))
    c = b.mix_rgb(b.math("MAXIMUM", band, edge), c, border)
    b.principled(Base_Color=c, Roughness=0.95, Sheen_Weight=0.6, Sheen_Roughness=0.5,
                 Normal=b.bump(pile.outputs["Fac"], 0.6, 0.004))
    return m


def stone(name, base, vein, rough=0.24, scale=1.0):
    m, b = M.new(name)
    pos = b.position()
    mp = b.n("ShaderNodeMapping")
    b.link(pos, mp.inputs["Vector"])
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    w = b.n("ShaderNodeTexWave", Vector=mp.outputs[0], _wave_type="BANDS", Scale=0.7, Distortion=12.0,
            Detail=6.0, Detail_Scale=1.2)
    n = b.n("ShaderNodeTexNoise", Vector=mp.outputs[0], Scale=3.0, Detail=6.0)
    # veins on the zero crossings of the distorted bands (steepest part: thin lines, not the
    # broad blobs that the band peaks give)
    c = b.ramp(w.outputs["Fac"], [(0.0, base), (0.475, base), (0.5, vein), (0.525, base), (1.0, base)])
    c = b.mix_rgb(b.math("MULTIPLY", n.outputs["Fac"], 0.2), c, tuple(v * 0.9 for v in base))
    b.principled(Base_Color=c, Roughness=rough, Coat_Weight=0.1, Coat_Roughness=0.2)
    return m


def books_mat(name, flat):
    """Cover colours per island; page edges where the face normal points at the fore-edge/top."""
    m, b = M.new(name)
    rnd = b.n("ShaderNodeNewGeometry").outputs["Random Per Island"]
    cols = [(0.62, 0.58, 0.50), (0.42, 0.14, 0.07), (0.30, 0.34, 0.26), (0.09, 0.12, 0.20),
            (0.06, 0.06, 0.06), (0.55, 0.38, 0.12), (0.50, 0.25, 0.15), (0.70, 0.66, 0.58),
            (0.20, 0.27, 0.33), (0.36, 0.30, 0.24), (0.75, 0.72, 0.66), (0.15, 0.22, 0.17)]
    c = b.ramp(rnd, [(i / len(cols), col) for i, col in enumerate(cols)])
    c.node.color_ramp.interpolation = "CONSTANT"
    nrm = b.n("ShaderNodeTexCoord").outputs["Normal"]
    sep = b.n("ShaderNodeSeparateXYZ")
    b.link(nrm, sep.inputs[0])
    if flat:
        paper = b.math("MAXIMUM", b.math("GREATER_THAN", b.math("ABSOLUTE", sep.outputs["X"]), 0.6),
                       b.math("GREATER_THAN", sep.outputs["Y"], 0.6))
    else:
        paper = b.math("MAXIMUM", b.math("GREATER_THAN", b.math("ABSOLUTE", sep.outputs["Z"]), 0.6),
                       b.math("GREATER_THAN", sep.outputs["Y"], 0.6))
    c = b.mix_rgb(paper, c, (0.78, 0.74, 0.64))
    b.principled(Base_Color=c, Roughness=0.6)
    return m


def art_mat(name, palette):
    m, b = M.new(name)
    co = b.coords("Object")
    sep = b.n("ShaderNodeSeparateXYZ")
    b.link(co, sep.inputs[0])
    x, z = sep.outputs["X"], sep.outputs["Z"]
    n = b.n("ShaderNodeTexNoise", Vector=co, Scale=9.0, Detail=6.0)
    jitter = b.math("MULTIPLY", b.math("SUBTRACT", n.outputs["Fac"], 0.5), 0.05)
    if palette == "ochre":
        bg, c1, c2 = (0.70, 0.66, 0.58), (0.56, 0.34, 0.12), (0.07, 0.065, 0.06)
        cx, cz, r = -0.18, 0.0, 0.26
    else:
        bg, c1, c2 = (0.68, 0.67, 0.61), (0.33, 0.39, 0.30), (0.46, 0.20, 0.11)
        cx, cz, r = 0.25, 0.02, 0.17
    # z of the panel centre is carried by f['z']; object coords are relative to the floor origin,
    # so the composition is centred with an offset stored on the material
    zc = b.n("ShaderNodeValue")
    zc.name = "zc"
    zrel = b.math("SUBTRACT", z, zc.outputs[0])
    dist = b.math("SQRT", b.math("ADD", b.math("POWER", b.math("SUBTRACT", x, cx), 2.0),
                                 b.math("POWER", b.math("SUBTRACT", zrel, cz), 2.0)))
    disc = b.math("LESS_THAN", b.math("ADD", dist, jitter), r)
    stroke = b.math("LESS_THAN", b.math("ABSOLUTE", b.math("ADD", b.math("SUBTRACT", zrel, -0.12),
                                                               b.math("MULTIPLY", b.math("SINE", b.math("MULTIPLY", x, 4.0)), 0.06))), 0.012 + 0.0)
    canvas = b.n("ShaderNodeTexNoise", Vector=co, Scale=900.0, Detail=2.0)
    col = b.mix_rgb(b.math("MULTIPLY", canvas.outputs["Fac"], 0.12), bg, tuple(v * 0.9 for v in bg))
    col = b.mix_rgb(disc, col, c1)
    col = b.mix_rgb(stroke, col, c2)
    b.principled(Base_Color=col, Roughness=0.85, Normal=b.bump(canvas.outputs["Fac"], 0.15, 0.001))
    return m


def shade_mat(name, col, on, transl=0.5):
    """Linen shade / opal glass: diffuse + translucent, plus warm emission when lights are on."""
    m, b = M.new(name)
    d = b.n("ShaderNodeBsdfDiffuse", Color=col)
    t = b.n("ShaderNodeBsdfTranslucent", Color=col)
    mix = b.n("ShaderNodeMixShader")
    mix.inputs[0].default_value = transl
    b.link(d.outputs[0], mix.inputs[1])
    b.link(t.outputs[0], mix.inputs[2])
    e = b.n("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*lighting.kelvin_rgb(2500), 1.0)
    b.link(_glow(b, m, on), e.inputs["Strength"])
    add = b.n("ShaderNodeAddShader")
    b.link(mix.outputs[0], add.inputs[0])
    b.link(e.outputs[0], add.inputs[1])
    b.link(add.outputs[0], b.out.inputs["Surface"])
    return m


def emitter_mat(name, on, off_col=(0.5, 0.5, 0.48)):
    m, b = M.new(name)
    d = b.n("ShaderNodeBsdfDiffuse", Color=off_col)
    e = b.n("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*lighting.kelvin_rgb(2700), 1.0)
    b.link(_glow(b, m, on), e.inputs["Strength"])
    add = b.n("ShaderNodeAddShader")
    b.link(d.outputs[0], add.inputs[0])
    b.link(e.outputs[0], add.inputs[1])
    b.link(add.outputs[0], b.out.inputs["Surface"])
    return m


def leaf_mat(name, cols, transl=0.25, rough=0.35, bands=False):
    m, b = M.new(name)
    rnd = b.n("ShaderNodeNewGeometry").outputs["Random Per Island"]
    col = b.ramp(rnd, [(i / (len(cols) - 1), c) for i, c in enumerate(cols)])
    if bands:
        co = b.coords("Object")
        w = b.n("ShaderNodeTexWave", Vector=co, _bands_direction="Z", Scale=9.0, Distortion=6.0, Detail=2.0)
        col = b.mix_rgb(b.math("MULTIPLY", w.outputs["Fac"], 0.5), col, (0.20, 0.27, 0.13))
    p = b.n("ShaderNodeBsdfPrincipled", Roughness=rough)
    b.link(col, p.inputs["Base Color"])
    t = b.n("ShaderNodeBsdfTranslucent")
    b.link(col, t.inputs["Color"])
    mix = b.n("ShaderNodeMixShader")
    mix.inputs[0].default_value = transl
    b.link(p.outputs[0], mix.inputs[1])
    b.link(t.outputs[0], mix.inputs[2])
    b.link(mix.outputs[0], b.out.inputs["Surface"])
    return m


def furniture_materials(mats):
    W = dict(mats)
    # grain follows each piece's long side (per-face "grain" attribute written by Part)
    W["oak_f"] = M.oak_grain("OakFurniture", light=(0.70, 0.56, 0.40), dark=(0.46, 0.345, 0.225), rough=0.42)
    W["oak_v"] = W["oak_f"]
    W["smoked_oak"] = M.oak_grain("SmokedOak", light=(0.24, 0.17, 0.11), dark=(0.12, 0.085, 0.055), rough=0.45)
    W["sofa"] = fabric("FabricOat", (0.60, 0.56, 0.49))
    W["headboard"] = fabric("FabricLinen", (0.50, 0.46, 0.40))
    W["linen_white"] = fabric("LinenWhite", (0.80, 0.78, 0.74), rough=0.85, bump=0.15)
    W["duvet"] = fabric("Duvet", (0.76, 0.74, 0.69), rough=0.85, bump=0.12)
    W["rust"] = fabric("FabricRust", (0.42, 0.15, 0.07))
    W["olive"] = fabric("FabricOlive", (0.25, 0.26, 0.13))
    W["charcoal"] = fabric("FabricCharcoal", (0.08, 0.08, 0.08))
    W["sage"] = fabric("FabricSage", (0.34, 0.38, 0.30))
    W["leather"] = leather("LeatherCognac", (0.32, 0.13, 0.05))
    W["leather_dark"] = leather("LeatherDark", (0.07, 0.045, 0.03))
    W["stone"] = stone("Quartzite", (0.74, 0.72, 0.68), (0.58, 0.56, 0.53))
    W["stone_dark"] = stone("Soapstone", (0.10, 0.10, 0.10), (0.20, 0.20, 0.19), rough=0.4)
    W["black"] = M.metal("BlackSteel", (0.015, 0.015, 0.015), 0.45, 0.6)
    W["steel"] = M.metal("Stainless", (0.55, 0.55, 0.54), 0.22, 1.0)
    W["alu"] = M.metal("Aluminium", (0.62, 0.62, 0.62), 0.3, 1.0)
    W["mirror"] = M.simple("Mirror", (0.92, 0.92, 0.92), 0.02, 1.0)
    W["black_glass"] = M.simple("BlackGlass", (0.008, 0.008, 0.008), 0.05, 0.0, Coat_Weight=1.0)
    W["ceramic_white"] = M.simple("CeramicWhite", (0.80, 0.78, 0.74), 0.25)
    W["ceramic_matte"] = M.simple("CeramicMatte", (0.72, 0.69, 0.63), 0.75)
    W["stoneware"] = M.simple("Stoneware", (0.09, 0.085, 0.08), 0.65)
    W["terracotta"] = M.simple("Terracotta", (0.46, 0.25, 0.15), 0.85)
    W["enamel"] = M.simple("Enamel", (0.84, 0.84, 0.82), 0.12, Coat_Weight=0.5)
    W["appliance"] = M.simple("ApplianceWhite", (0.80, 0.80, 0.79), 0.3)
    W["paper"] = M.simple("Paper", (0.80, 0.77, 0.70), 0.7)
    W["lemon"] = M.simple("Lemon", (0.78, 0.55, 0.05), 0.45)
    W["soil_in"] = M.simple("PotSoil", (0.06, 0.045, 0.03), 0.95)
    W["books"] = books_mat("BookCovers", flat=False)
    W["books_flat"] = books_mat("BookCoversFlat", flat=True)
    W["shade"] = shade_mat("LampShadeLinen", (0.78, 0.72, 0.62), on=6.0)
    W["opal"] = shade_mat("OpalGlass", (0.85, 0.84, 0.80), on=9.0, transl=0.6)
    W["opal"]["hv_group"] = "pendant"
    W["emitter"] = emitter_mat("Emitter", on=40.0)
    W["emitter"]["hv_group"] = "pendant"
    W["emitter_can"] = emitter_mat("EmitterCan", on=40.0)
    W["emitter_can"]["hv_group"] = "can,soffit"
    W["fig_leaf"] = leaf_mat("FigLeaf", [(0.025, 0.07, 0.02), (0.04, 0.10, 0.025), (0.06, 0.13, 0.035)], rough=0.3)
    W["olive_leaf"] = leaf_mat("OliveLeaf", [(0.14, 0.17, 0.10), (0.20, 0.23, 0.14), (0.27, 0.29, 0.19)], rough=0.45)
    W["snake_leaf"] = leaf_mat("SnakeLeaf", [(0.03, 0.08, 0.03), (0.05, 0.11, 0.04)], rough=0.3, bands=True)
    W["twig"] = M.simple("Twig", (0.16, 0.12, 0.08), 0.8)
    return W


# ------------------------------------------------------------------------------------------------
# lights
def add_light(name, col, loc, watts, radius=0.05, spot=None, rot=None, group="lamp"):
    ld = bpy.data.lights.new(name, "SPOT" if spot else "POINT")
    ld.energy = 0.0
    ld.color = lighting.kelvin_rgb(KELVIN[0])
    ld.shadow_soft_size = radius
    if spot:
        ld.spot_size = math.radians(spot)
        ld.spot_blend = 0.7
    ob = bpy.data.objects.new(name, ld)
    col.objects.link(ob)
    ob.location = loc
    if rot is not None:
        ob.rotation_euler = rot
    ob["hv_light_on"] = float(watts)
    ob["hv_kind"] = "light"
    ob["hv_group"] = group
    ob.hide_render = True
    return ob


LIGHT_GROUPS = ("lamp", "pendant", "can", "soffit")
KELVIN = [3000]


def set_interior_lights(on, level=1.0, groups=None):
    """Switch artificial lights. groups: subset of LIGHT_GROUPS (None = all); level dims them."""
    groups = set(LIGHT_GROUPS if groups is None else groups)
    for ob in bpy.data.objects:
        if "hv_light_on" in ob:
            lit = on and ob.get("hv_group", "lamp") in groups
            ob.data.energy = ob["hv_light_on"] * level if lit else 0.0
            ob.hide_render = not lit
    for mt in bpy.data.materials:
        if "hv_glow_on" in mt and mt.node_tree:
            nd = mt.node_tree.nodes.get("glow")
            mg = set(str(mt.get("hv_group", "lamp")).split(","))
            if nd:
                nd.outputs[0].default_value = mt["hv_glow_on"] * level if (on and mg & groups) else 0.0


def parse_lights(text):
    """'all' | 'none' | 'pendant,lamp@0.6' -> (on, level, groups)."""
    if not text or text == "none":
        return False, 1.0, None
    level = 1.0
    if "@" in text:
        text, lv = text.split("@")
        level = float(lv)
    groups = None if text == "all" else [g for g in text.split(",") if g]
    return True, level, groups


# ------------------------------------------------------------------------------------------------
class Ctx:
    def __init__(self, spec, W, col, lcol):
        self.spec, self.W, self.col, self.lcol = spec, W, col, lcol
        self.rooms = {r["id"]: r for r in spec["rooms"]}
        self.watts = spec.get("lights", {}).get("watts", {})

    def ceiling(self, room):
        return self.rooms[room]["ceiling"]


def world(f, x, y, z=0.0):
    a = math.radians(f.get("rot", 0))
    px, py = f["pos"]
    return (px + x * math.cos(a) - y * math.sin(a), py + x * math.sin(a) + y * math.cos(a), z)


def emit(c, f, part, kind, support=None, suffix="", **extra):
    if part.empty():
        return None
    part.name = f"F_{f['id']}{suffix}"
    ob = part.obj(c.col, f["pos"], f.get("rot", 0))
    ob.name = part.name
    U.tag(ob, kind, support=support, room=f["room"], **extra)
    return ob


# ---- small reusable decor -------------------------------------------------------------------
def book_stack(p, x, y, z, n, rng, W, size=(0.24, 0.17), max_h=None):
    """Books lying flat, spines toward -y. Returns top z."""
    for i in range(n):
        w = size[0] * rng.uniform(0.8, 1.1)
        d = size[1] * rng.uniform(0.85, 1.1)
        t = rng.uniform(0.018, 0.04)
        a = rng.uniform(-6, 6)
        p.cbox((x + rng.uniform(-0.01, 0.01), y + rng.uniform(-0.008, 0.008), z + t / 2), (w, d, t),
               W["books_flat"], r=0.002, seg=1, rot=(0, 0, a))
        z += t
    return z


def vase(p, x, y, z, h, r, mat, kind="tall"):
    if kind == "tall":
        prof = [(0, 0), (r * 0.7, 0), (r, h * 0.25), (r * 0.9, h * 0.6), (r * 0.45, h * 0.88),
                (r * 0.5, h), (r * 0.38, h), (0, h * 0.97)]
    elif kind == "bowl":
        prof = [(0, 0), (r * 0.45, 0), (r * 0.85, h * 0.55), (r, h), (r - 0.006, h), (r * 0.82, h * 0.6),
                (r * 0.4, 0.008), (0, 0.008)]
    else:  # jar
        prof = [(0, 0), (r, 0), (r, h * 0.85), (r * 0.75, h), (0, h)]
    p.lathe(x, y, z, prof, mat)


def branches(p, x, y, z, h, rng, W, n=4, leaves=True):
    for i in range(n):
        a = rng.uniform(0, 2 * math.pi)
        lean = rng.uniform(0.15, 0.4)
        pts = []
        for k in range(6):
            t = k / 5
            pts.append(Vector((x + math.cos(a) * lean * h * t * t, y + math.sin(a) * lean * h * t * t,
                               z + h * t * rng.uniform(0.95, 1.0))))
        p.tube(pts, [0.004 * (1 - 0.6 * k / 5) for k in range(6)], W["twig"], segs=5)
        if not leaves:
            continue
        bm = bmesh.new()
        for k in range(14):
            t = 0.35 + 0.65 * k / 13
            seg = min(4, int(t * 5))
            q = pts[seg].lerp(pts[seg + 1], t * 5 - seg)
            d = (pts[seg + 1] - pts[seg]).normalized()
            side = d.cross(UP).normalized() if abs(d.z) < 0.99 else Vector((1, 0, 0))
            for s in (-1, 1):
                ld = (d * 0.6 + side * s * 0.8).normalized()
                m = Matrix.Translation(q) @ ld.to_track_quat("X", "Z").to_matrix().to_4x4()
                leaf_mesh(bm, m, 0.055, 0.013, fold=0.2, curl=0.1, n=3)
        p.add_bm(bm, W["olive_leaf"], True)


def table_lamp(c, f, x, y, z, suffix, scale=1.0):
    W = c.W
    p = Part("lamp")
    s = scale
    p.lathe(x, y, z, [(0, 0), (0.06 * s, 0), (0.085 * s, 0.07 * s), (0.08 * s, 0.17 * s),
                      (0.04 * s, 0.25 * s), (0.015 * s, 0.27 * s), (0, 0.27 * s)], W["ceramic_matte"])
    p.cyl(x, y, z + 0.27 * s, z + 0.33 * s, 0.006, W["bronze"], seg=10)
    p.cyl(x, y, z + 0.30 * s, z + 0.50 * s, 0.15 * s, W["shade"], seg=40, r_top=0.125 * s, cap=False)
    ob = emit(c, f, p, "lamp", support="furniture", suffix=suffix)
    wx, wy, _ = world(f, x, y)
    add_light(f"L_{f['id']}{suffix}", c.lcol, (wx, wy, z + 0.40 * s), c.watts.get("table_lamp", 20), radius=0.04)
    return ob


# ---- living -------------------------------------------------------------------------------------
def b_rug(c, f):
    sx, sy, _ = f["size"]
    pal = {"oat": ((0.60, 0.55, 0.46), (0.36, 0.30, 0.24)), "grey": ((0.40, 0.39, 0.37), (0.20, 0.19, 0.18))}
    field, border = pal[f.get("color", "oat")]
    mat = rug_mat(f"Rug_{f['id']}", field, border, sx, sy)
    p = Part("rug")
    p.box(-sx / 2, -sy / 2, 0.0, sx / 2, sy / 2, 0.010, mat, r=0.004, seg=1)
    emit(c, f, p, "rug", support="floor")


def b_sofa(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("sofa")
    p.box(-W / 2 + 0.1, -D / 2 + 0.12, 0.0, W / 2 - 0.1, D / 2 - 0.1, 0.07, m["black"])
    p.box(-W / 2, -D / 2, 0.07, W / 2, D / 2, 0.38, m["sofa"], r=0.03, seg=3)
    arm = 0.17
    for s in (-1, 1):
        x0, x1 = (-W / 2, -W / 2 + arm) if s < 0 else (W / 2 - arm, W / 2)
        p.box(x0, -D / 2, 0.30, x1, D / 2, 0.60, m["sofa"], r=0.06, seg=4)
    p.box(-W / 2 + arm - 0.01, D / 2 - 0.2, 0.30, W / 2 - arm + 0.01, D / 2, H - 0.12, m["sofa"], r=0.06, seg=4)
    inner = W - 2 * arm
    n = 3 if inner > 1.6 else 2
    for i in range(n):
        x0 = -inner / 2 + inner * i / n
        x1 = x0 + inner / n
        p.box(x0 + 0.004, -D / 2 + 0.02, 0.36, x1 - 0.004, D / 2 - 0.19, 0.50, m["sofa"], r=0.05, seg=4)
        p.cbox(((x0 + x1) / 2, D / 2 - 0.29, H - 0.10), (inner / n - 0.012, 0.18, 0.30), m["sofa"], r=0.07, seg=4,
               rot=(-12, 0, 0))
    emit(c, f, p, "furniture", support="floor")
    d = Part("pillows")
    d.cbox((-inner / 2 + 0.28, D / 2 - 0.42, 0.66), (0.46, 0.14, 0.44), m["rust"], r=0.06, seg=4, rot=(-15, 0, 8))
    d.cbox((inner / 2 - 0.30, D / 2 - 0.42, 0.65), (0.44, 0.14, 0.42), m["sage"], r=0.06, seg=4, rot=(-15, 0, -10))
    emit(c, f, d, "decor", suffix="_pillows")


def b_lounge_chair(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("lounge")
    xs = W / 2 - 0.05
    for sx in (-1, 1):
        p.tube([(sx * xs, -D / 2 + 0.07, 0.0), (sx * xs, -D / 2 + 0.075, 0.56)], [0.021, 0.017], m["oak_f"], 10)
        p.tube([(sx * xs, D / 2 - 0.12, 0.0), (sx * xs, D / 2 - 0.10, 0.56)], [0.021, 0.017], m["oak_f"], 10)
        p.box(sx * xs - 0.03, -D / 2 + 0.03, 0.56, sx * xs + 0.03, D / 2 - 0.06, 0.59, m["oak_f"], r=0.012, seg=2)
        p.tube([(sx * xs, D / 2 - 0.12, 0.30), (sx * xs, D / 2 - 0.02, H)], [0.017, 0.015], m["oak_f"], 10)
        p.box(sx * xs - 0.015, -D / 2 + 0.07, 0.26, sx * xs + 0.015, D / 2 - 0.10, 0.30, m["oak_f"], r=0.005, seg=1)
    for yy in (-D / 2 + 0.07, D / 2 - 0.11):
        p.box(-xs, yy - 0.015, 0.26, xs, yy + 0.015, 0.30, m["oak_f"], r=0.005, seg=1)
    p.box(-xs + 0.035, -D / 2 + 0.05, 0.30, xs - 0.035, D / 2 - 0.12, 0.42, m["leather"], r=0.045, seg=4)
    p.cbox((0, D / 2 - 0.12, 0.58), (2 * xs - 0.08, 0.10, 0.36), m["leather"], r=0.045, seg=4, rot=(-16, 0, 0))
    emit(c, f, p, "furniture", support="floor")


def b_coffee_table(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("coffee")
    p.box(-W / 2, -D / 2, H - 0.045, W / 2, D / 2, H, m["oak_f"], r=0.008, seg=2)
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (W / 2 - 0.08), sy * (D / 2 - 0.08)
            p.box(x - 0.03, y - 0.03, 0.0, x + 0.03, y + 0.03, H - 0.045, m["oak_f"], r=0.004, seg=1)
    p.box(-W / 2 + 0.08, -D / 2 + 0.08, 0.06, W / 2 - 0.08, D / 2 - 0.08, 0.085, m["oak_f"], r=0.004, seg=1)
    emit(c, f, p, "furniture", support="floor")
    rng = random.Random(11)
    d = Part("coffee_decor")
    book_stack(d, -0.32, 0.02, H, 3, rng, m, size=(0.32, 0.25))
    vase(d, 0.28, -0.04, H, 0.07, 0.14, m["stoneware"], "bowl")
    vase(d, 0.36, 0.17, H, 0.16, 0.05, m["ceramic_matte"], "tall")
    branches(d, 0.36, 0.17, H + 0.14, 0.34, rng, m, n=3)
    emit(c, f, d, "decor", support="furniture", suffix="_decor")
    d2 = Part("coffee_shelf")
    book_stack(d2, -0.2, 0.0, 0.085, 2, rng, m, size=(0.30, 0.22))
    emit(c, f, d2, "decor", support="furniture", suffix="_shelf")


def b_side_table(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("side")
    p.lathe(0, 0, 0, [(0, 0), (W / 2 * 0.8, 0), (W / 2 * 0.62, H * 0.5), (W / 2 * 0.8, H - 0.03), (W / 2, H - 0.02),
                      (W / 2, H), (0, H)], m["stoneware"], seg=36)
    emit(c, f, p, "furniture", support="floor")
    d = Part("side_decor")
    book_stack(d, -0.02, 0.0, H, 2, random.Random(3), m, size=(0.2, 0.15))
    emit(c, f, d, "decor", support="furniture", suffix="_decor")


def b_floor_lamp(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("floorlamp")
    p.cyl(0, 0, 0.0, 0.025, 0.15, m["bronze"], seg=32)
    p.cyl(0, 0, 0.025, H - 0.25, 0.011, m["bronze"], seg=12)
    p.cyl(0, 0, H - 0.30, H, W / 2, m["shade"], seg=40, r_top=W / 2 * 0.88, cap=False)
    emit(c, f, p, "lamp", support="floor")
    x, y, _ = world(f, 0, 0)
    add_light(f"L_{f['id']}", c.lcol, (x, y, H - 0.16), c.watts.get("floor_lamp", 35), radius=0.05)


def b_credenza(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("credenza")
    p.box(-W / 2 + 0.06, -D / 2 + 0.06, 0.0, W / 2 - 0.06, D / 2 - 0.02, 0.08, m["black"])
    p.box(-W / 2, -D / 2 + 0.02, 0.08, W / 2, D / 2, H, m["oak_f"], r=0.004, seg=1)
    n = 4
    for i in range(n):
        x0 = -W / 2 + W * i / n
        x1 = x0 + W / n
        p.box(x0 + 0.002, -D / 2, 0.085, x1 - 0.002, -D / 2 + 0.021, H - 0.005, m["oak_v"], r=0.002, seg=1)
    emit(c, f, p, "furniture", support="floor")
    rng = random.Random(21)
    d = Part("credenza_decor")
    book_stack(d, 0.55, 0.02, H, 4, rng, m, size=(0.28, 0.21))
    vase(d, 1.05, 0.02, H, 0.36, 0.09, m["stoneware"], "tall")
    branches(d, 1.05, 0.02, H + 0.3, 0.6, rng, m, n=5)
    vase(d, 0.15, 0.0, H, 0.08, 0.16, m["ceramic_matte"], "bowl")
    emit(c, f, d, "decor", support="furniture", suffix="_decor")
    table_lamp(c, f, -1.15, 0.02, H, "_lamp", scale=1.1)


def b_art(c, f):
    W, D, H = f["size"]
    z = f.get("z", 1.2)
    m = c.W
    mat = art_mat(f"Art_{f['id']}", f.get("palette", "ochre"))
    mat.node_tree.nodes["zc"].outputs[0].default_value = z + H / 2
    p = Part("art")
    fw = 0.022
    p.box(-W / 2 + fw, -D / 2 + 0.004, z + fw, W / 2 - fw, D / 2, z + H - fw, mat)
    for (x0, z0, x1, z1) in ((-W / 2, z, W / 2, z + fw), (-W / 2, z + H - fw, W / 2, z + H),
                             (-W / 2, z + fw, -W / 2 + fw, z + H - fw), (W / 2 - fw, z + fw, W / 2, z + H - fw)):
        p.box(x0, -D / 2, z0, x1, D / 2, z1, m["oak_f"])
    emit(c, f, p, "decor")


# ---- plants -------------------------------------------------------------------------------------
def pot(p, r, h, mat, W):
    p.lathe(0, 0, 0, [(0, 0), (r * 0.78, 0), (r, h * 0.96), (r * 0.99, h), (0, h)], mat, seg=36)
    p.cyl(0, 0, h, h + 0.004, r * 0.92, W["soil_in"], seg=36)


def b_potted(c, f):
    W = c.W
    sx, sy, H = f["size"]
    sp = f.get("species", "fig")
    rng = random.Random(f.get("seed", 1))
    r = sx / 2
    p = Part("pot")
    if sp == "olive":
        ph = 0.48
        pot(p, r, ph, W["terracotta"], W)
    elif sp == "fig":
        ph = 0.42 if H > 1.5 else 0.32
        pot(p, r * 0.95, ph, W["ceramic_white"], W)
    else:
        ph = 0.34
        pot(p, r, ph, W["stoneware"], W)
    z0 = ph + 0.004
    bm = bmesh.new()
    if sp == "fig":
        stems = [(0.0, 0.0, H)] + ([(0.03, -0.02, H * 0.72)] if H > 1.5 else [])
        for (ox, oy, top) in stems:
            pts = []
            lean = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), 0)).normalized() * 0.12
            for k in range(8):
                t = k / 7
                pts.append(Vector((ox + lean.x * t * t + 0.02 * math.sin(t * 5), oy + lean.y * t * t,
                                   z0 + (top - z0 - 0.15) * t)))
            p.tube(pts, [0.022 * (1 - 0.6 * k / 7) for k in range(8)], W["twig"], segs=8)
            n_leaf = int((top - z0) * 22)
            for i in range(n_leaf):
                t = 0.30 + 0.70 * i / max(1, n_leaf - 1)
                seg = min(6, int(t * 7))
                q = pts[seg].lerp(pts[seg + 1], t * 7 - seg)
                a = i * 2.399 + rng.uniform(-0.2, 0.2)
                pitch = math.radians(12 + 30 * t + rng.uniform(-8, 8))   # top leaves a little more upright
                d = Vector((math.cos(a) * math.cos(pitch), math.sin(a) * math.cos(pitch), math.sin(pitch)))
                pet = d.copy()
                pet.z += 0.6
                pet.normalize()
                p.tube([q, q + pet * 0.07], [0.005, 0.004], W["twig"], segs=4)
                base = q + pet * 0.07
                Lh = rng.uniform(0.24, 0.33) * (0.75 + 0.3 * (1 - t))
                m = Matrix.Translation(base) @ d.to_track_quat("X", "Z").to_matrix().to_4x4()
                leaf_mesh(bm, m, Lh, Lh * 0.7, fold=0.16, curl=0.22, n=6, tip=0.5)
        p.add_bm(bm, W["fig_leaf"], True)
    elif sp == "olive":
        for s in range(3):
            a = s * 2.1 + rng.uniform(-0.3, 0.3)
            pts = []
            for k in range(9):
                t = k / 8
                out = 0.05 + 0.25 * t * t
                pts.append(Vector((math.cos(a) * out + rng.gauss(0, 0.01), math.sin(a) * out + rng.gauss(0, 0.01),
                                   z0 + (H - z0 - 0.35) * t * rng.uniform(0.85, 1.0))))
            p.tube(pts, [0.024 * (1 - 0.65 * k / 8) for k in range(9)], W["bark"] if "bark" in W else W["twig"], segs=8)
            # sprays from the upper half
            for j in range(30):
                t = rng.uniform(0.5, 1.0)
                seg = min(7, int(t * 8))
                q = pts[seg].lerp(pts[seg + 1], t * 8 - seg)
                d = (Vector((rng.gauss(0, 0.7), rng.gauss(0, 0.7), 0.9 + rng.random())) +
                     Vector((math.cos(a), math.sin(a), 0)) * 0.6).normalized()
                ln = rng.uniform(0.18, 0.34)
                tw = [q + d * ln * u / 4 + Vector((0, 0, -0.04 * (u / 4) ** 2)) for u in range(5)]
                p.tube(tw, [0.004, 0.0035, 0.003, 0.0022, 0.0015], W["twig"], segs=4)
                for u in range(24):
                    tt = 0.08 + 0.92 * u / 23
                    k = min(3, int(tt * 4))
                    qq = tw[k].lerp(tw[k + 1], tt * 4 - k)
                    dd = (tw[k + 1] - tw[k]).normalized()
                    side = dd.cross(UP).normalized()
                    for sgn in (-1, 1):
                        ld = (dd * 0.55 + side * sgn * 0.7 + Vector((0, 0, rng.uniform(-0.3, 0.2)))).normalized()
                        m = Matrix.Translation(qq) @ ld.to_track_quat("X", "Z").to_matrix().to_4x4()
                        leaf_mesh(bm, m, rng.uniform(0.06, 0.085), 0.014, fold=0.15, curl=0.12, n=3)
        p.add_bm(bm, W["olive_leaf"], True)
    else:  # snake plant
        n = rng.randint(9, 13)
        for i in range(n):
            a = i * 2.399 + rng.uniform(-0.3, 0.3)
            rr = rng.uniform(0.0, r * 0.55)
            bx, by = math.cos(a) * rr, math.sin(a) * rr
            h = (H - z0) * rng.uniform(0.55, 1.0)
            tilt = rng.uniform(0.03, 0.18)
            w = rng.uniform(0.045, 0.07)
            twist = rng.uniform(-0.6, 0.6)
            rows = []
            for k in range(9):
                t = k / 8
                ww = w * (1.0 if t < 0.7 else (1 - t) / 0.3) * (0.7 + 0.3 * min(1, t * 4))
                ang = a + twist * t
                cx = bx + math.cos(a) * tilt * h * t * t
                cy = by + math.sin(a) * tilt * h * t * t
                ex, ey = -math.sin(ang) * ww / 2, math.cos(ang) * ww / 2
                nx, ny = math.cos(ang) * 0.008, math.sin(ang) * 0.008
                z = z0 + h * t
                rows.append([bm.verts.new((cx - ex - nx, cy - ey - ny, z)), bm.verts.new((cx, cy, z)),
                             bm.verts.new((cx + ex - nx, cy + ey - ny, z))])
            for ra, rb in zip(rows[:-1], rows[1:]):
                for k in range(2):
                    bm.faces.new((ra[k], ra[k + 1], rb[k + 1], rb[k]))
        p.add_bm(bm, W["snake_leaf"], True)
    emit(c, f, p, "decor", support="floor")


# ---- dining / kitchen ---------------------------------------------------------------------------
def chair(c, f, name, x, y, rot, seat_mat):
    m = c.W
    p = Part("chair")
    s = 0.46
    for sx in (-1, 1):
        p.tube([(sx * 0.2, -0.2, 0.0), (sx * 0.205, -0.19, 0.45)], [0.017, 0.015], m["oak_f"], 8)
        p.tube([(sx * 0.2, 0.2, 0.0), (sx * 0.2, 0.2, 0.45), (sx * 0.2, 0.225, 0.80)], [0.018, 0.016, 0.014], m["oak_f"], 8)
    p.box(-s / 2, -s / 2, 0.42, s / 2, s / 2 - 0.02, 0.45, m["oak_f"], r=0.008, seg=2)
    p.box(-s / 2 + 0.02, -s / 2 + 0.02, 0.45, s / 2 - 0.02, s / 2 - 0.05, 0.475, seat_mat, r=0.012, seg=3)
    p.cbox((0, 0.225, 0.72), (0.44, 0.022, 0.12), m["oak_f"], r=0.008, seg=2, rot=(-6, 0, 0))
    for yy in (-0.19, 0.2):
        p.box(-0.2, yy - 0.01, 0.16, 0.2, yy + 0.01, 0.19, m["oak_f"])
    wx, wy, _ = world(f, x, y)
    ob = p.obj(c.col, (wx, wy, 0), f.get("rot", 0) + rot)
    ob.name = name
    U.tag(ob, "furniture", support="floor", room=f["room"])
    return ob


def b_dining_table(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("dining")
    p.box(-W / 2, -D / 2, H - 0.04, W / 2, D / 2, H, m["oak_f"], r=0.01, seg=2)
    for sx in (-1, 1):
        x = sx * (W / 2 - 0.32)
        p.box(x - 0.045, -D / 2 + 0.12, 0.0, x + 0.045, D / 2 - 0.12, 0.05, m["oak_f"], r=0.006, seg=1)
        p.box(x - 0.035, -0.06, 0.05, x + 0.035, 0.06, H - 0.04, m["oak_f"], r=0.006, seg=1)
        p.box(x - 0.045, -D / 2 + 0.14, H - 0.1, x + 0.045, D / 2 - 0.14, H - 0.04, m["oak_f"], r=0.004, seg=1)
    p.box(-W / 2 + 0.32, -0.03, H - 0.11, W / 2 - 0.32, 0.03, H - 0.04, m["oak_f"])
    emit(c, f, p, "furniture", support="floor")
    n = f.get("chairs", 6)
    per = n // 2
    for i in range(per):
        x = -W / 2 + W * (i + 0.5) / per
        chair(c, f, f"F_{f['id']}_chair_s{i}", x, -D / 2 - 0.12, 180, m["leather_dark"])
        chair(c, f, f"F_{f['id']}_chair_n{i}", x, D / 2 + 0.12, 0, m["leather_dark"])
    d = Part("dining_decor")
    vase(d, 0.0, 0.0, H, 0.09, 0.19, m["ceramic_matte"], "bowl")
    rng = random.Random(4)
    for k in range(6):
        a = k * 1.1 + rng.uniform(-0.2, 0.2)
        rr = 0.06 if k < 5 else 0.0
        d.sphere((math.cos(a) * rr, math.sin(a) * rr, H + 0.045 + (0.035 if k == 5 else 0)), 0.034, m["lemon"],
                 seg=16, rings=8, scale=(1.0, 1.18, 0.95))
    emit(c, f, d, "decor", support="furniture", suffix="_decor")


def b_pendants(c, f):
    W, D, _ = f["size"]
    m = c.W
    n = f.get("count", 3)
    style = f.get("style", "globe")
    bottom = f.get("bottom", 1.7)
    ceil = c.ceiling(f["room"])
    p = Part("pendants")
    for i in range(n):
        x = -W / 2 + W * (i + 0.5) / n
        wx, wy, _ = world(f, x, 0)
        p.cyl(x, 0, ceil - 0.018, ceil, 0.06, m["bronze"], seg=24)
        if style == "globe":
            r = 0.15
            p.cyl(x, 0, bottom + 2 * r - 0.01, ceil - 0.018, 0.0025, m["black"], seg=6)
            p.cyl(x, 0, bottom + 2 * r - 0.02, bottom + 2 * r + 0.02, 0.025, m["bronze"], seg=16)
            add_light(f"L_{f['id']}_{i}", c.lcol, (wx, wy, bottom + r), c.watts.get("globe", 25), radius=0.09,
                      group="pendant")
        else:
            h = 0.30
            p.cyl(x, 0, bottom + h, ceil - 0.018, 0.0025, m["black"], seg=6)
            p.cyl(x, 0, bottom, bottom + h, 0.075, m["bronze"], seg=32, cap=False)
            p.cyl(x, 0, bottom + h - 0.006, bottom + h, 0.075, m["bronze"], seg=32)
            p.cyl(x, 0, bottom + 0.05, bottom + 0.056, 0.06, m["emitter"], seg=24)
            add_light(f"L_{f['id']}_{i}", c.lcol, (wx, wy, bottom + 0.045), c.watts.get("cylinder", 22),
                      radius=0.05, spot=80, group="pendant")
    emit(c, f, p, "lamp", allow="ceiling")
    if style == "globe":
        g = Part("globes")
        for i in range(n):
            x = -W / 2 + W * (i + 0.5) / n
            g.sphere((x, 0, bottom + 0.15), 0.15, m["opal"], seg=32, rings=16)
        ob = emit(c, f, g, "lamp", suffix="_globes", allow="ceiling", parent=f"F_{f['id']}")
        ob.visible_shadow = False


def kitchen_fronts(p, m, x0, x1, z0, z1, y, kind, gap=0.003, mat=None):
    mat = mat or m["oak_v"]
    if kind == "drawers":
        hs = [0.0, 0.22, 0.48, 1.0]
        for a, b in zip(hs[:-1], hs[1:]):
            za, zb = z0 + (z1 - z0) * a, z0 + (z1 - z0) * b
            p.box(x0 + gap, y, za + gap, x1 - gap, y + 0.02, zb - gap, mat, r=0.002, seg=1)
    else:
        p.box(x0 + gap, y, z0 + gap, x1 - gap, y + 0.02, z1 - gap, mat, r=0.002, seg=1)


def b_kitchen_run(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("kitchen")
    top = 0.03
    zc = H - top
    p.box(-W / 2, -D / 2 + 0.08, 0.0, W / 2, D / 2, 0.10, m["black"])
    p.box(-W / 2, -D / 2 + 0.02, 0.10, W / 2, D / 2, zc, m["oak_f"])
    sink_local = f.get("sink_x", f["pos"][0]) - f["pos"][0]
    n = max(1, round(W / 0.6))
    bw = W / n
    for i in range(n):
        x0 = -W / 2 + bw * i
        x1 = x0 + bw
        kind = "door" if (x0 <= sink_local <= x1 or abs((x0 + x1) / 2 - sink_local) < bw) else ("drawers" if i % 3 != 1 else "door")
        kitchen_fronts(p, m, x0, x1, 0.10, zc, -D / 2, kind)
    # countertop with a sink opening
    sw, sd = 0.76, 0.42
    sy0, sy1 = -0.21, 0.21
    xa, xb = sink_local - sw / 2, sink_local + sw / 2
    yf = -D / 2 - 0.02
    p.box(-W / 2, yf, zc, xa, D / 2, H, m["stone"], r=0.002, seg=1)
    p.box(xb, yf, zc, W / 2, D / 2, H, m["stone"], r=0.002, seg=1)
    p.box(xa, yf, zc, xb, sy0 - 0.0, H, m["stone"])
    p.box(xa, sy1, zc, xb, D / 2, H, m["stone"])
    # basin: open box under the opening
    bz = zc - 0.20
    p.box(xa, sy0, bz, xb, sy1, bz + 0.01, m["steel"])
    for (a0, b0, a1, b1) in ((xa, sy0, xb, sy0 + 0.01), (xa, sy1 - 0.01, xb, sy1),
                             (xa, sy0, xa + 0.01, sy1), (xb - 0.01, sy0, xb, sy1)):
        p.box(a0, b0, bz, a1, b1, zc, m["steel"])
    # faucet (bronze gooseneck)
    fy = D / 2 - 0.07
    arc = [(sink_local, fy, H), (sink_local, fy, H + 0.28)]
    for k in range(1, 8):
        a = math.pi * k / 7
        arc.append((sink_local, fy - 0.11 * (1 - math.cos(a)), H + 0.28 + 0.09 * math.sin(a)))
    arc.append((sink_local, fy - 0.22, H + 0.22))
    p.tube(arc, 0.012, m["bronze"], 12)
    p.cyl(sink_local, fy, H, H + 0.03, 0.028, m["bronze"], seg=20)
    # backsplash to the window sill, open oak shelves right of the window
    p.box(-W / 2, D / 2 - 0.015, H, W / 2, D / 2, 1.05, m["stone"])
    win = next(o for o in c.spec["openings"] if o["id"] == f.get("window", "kitchen_win"))
    win_r = win["range"][1] - f["pos"][0]
    for z in (1.45, 1.85):
        p.box(win_r + 0.06, D / 2 - 0.26, z, W / 2, D / 2, z + 0.035, m["oak_f"], r=0.003, seg=1)
    emit(c, f, p, "built_in", support="floor")
    rng = random.Random(8)
    d = Part("kitchen_decor")
    # board leaning on the backsplash, crock with utensils, stacked bowls on the shelves
    d.cbox((sink_local - 0.75, D / 2 - 0.045, H + 0.2), (0.34, 0.022, 0.42), m["oak_f"], r=0.008, seg=2, rot=(-8, 0, 0))
    vase(d, sink_local + 0.75, D / 2 - 0.16, H, 0.17, 0.065, m["ceramic_white"], "jar")
    for k in range(5):
        a = k * 1.25
        d.tube([(sink_local + 0.75 + 0.02 * math.cos(a), D / 2 - 0.16 + 0.02 * math.sin(a), H + 0.05),
                (sink_local + 0.75 + 0.05 * math.cos(a), D / 2 - 0.16 + 0.05 * math.sin(a), H + 0.36)],
               0.006, m["oak_f"], 5)
    emit(c, f, d, "decor", support="furniture", suffix="_decor")
    sx0 = win_r + 0.06
    for li, (z, items) in enumerate(((1.485, ("bowls", "jar", "jar")), (1.885, ("bowls", "vase")))):
        d = Part("kitchen_shelf")
        x = sx0 + 0.12
        for it in items:
            if it == "bowls":
                for s in range(3):
                    vase(d, x + 0.06, D / 2 - 0.13, z + s * 0.035, 0.05, 0.10 - s * 0.006, m["ceramic_white"], "bowl")
                x += 0.27
            elif it == "jar":
                vase(d, x + 0.05, D / 2 - 0.13, z, rng.uniform(0.14, 0.2), 0.05, m["stoneware"], "jar")
                x += 0.15
            else:
                vase(d, x + 0.05, D / 2 - 0.13, z, 0.22, 0.06, m["terracotta"], "tall")
                x += 0.2
        emit(c, f, d, "decor", support="furniture", suffix=f"_shelf{li}")


def b_tall_units(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("tall")
    p.box(-W / 2, -D / 2 + 0.08, 0.0, W / 2, D / 2, 0.10, m["black"])
    p.box(-W / 2, -D / 2 + 0.02, 0.10, W / 2, D / 2, H, m["oak_f"])
    bays = [0.9, 0.6, 0.9, W - 2.4]
    x = -W / 2
    for i, bw in enumerate(bays):
        x0, x1 = x, x + bw
        y = -D / 2
        if i == 1:      # oven column
            kitchen_fronts(p, m, x0, x1, 0.10, 0.82, y, "door")
            p.box(x0 + 0.01, y - 0.002, 0.84, x1 - 0.01, y + 0.02, 1.44, m["black_glass"], r=0.003, seg=1)
            p.box(x0 + 0.06, y - 0.03, 1.36, x1 - 0.06, y - 0.012, 1.375, m["bronze"])
            kitchen_fronts(p, m, x0, x1, 1.46, H, y, "door")
        else:
            nd = 2 if bw > 0.7 else 1
            for k in range(nd):
                a0 = x0 + bw * k / nd
                a1 = a0 + bw / nd
                kitchen_fronts(p, m, a0, a1, 0.10, H, y, "door")
                hx = a1 - 0.05 if (k == 0 and nd == 2) else a0 + 0.05
                p.box(hx - 0.008, y - 0.035, 0.85, hx + 0.008, y - 0.012, 1.45, m["bronze"])
                p.box(hx - 0.008, y - 0.02, 0.85, hx + 0.008, y + 0.0, 0.865, m["bronze"])
                p.box(hx - 0.008, y - 0.02, 1.435, hx + 0.008, y + 0.0, 1.45, m["bronze"])
        x = x1
    ceil = c.ceiling(f["room"])
    p.box(-W / 2, -D / 2 + 0.02, H, W / 2, D / 2, ceil, m["plaster"])
    emit(c, f, p, "built_in", support="floor")


def b_island(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("island")
    t = 0.04
    over = 0.30
    p.box(-W / 2, -D / 2, H - t, W / 2, D / 2, H, m["stone"], r=0.003, seg=1)
    for s in (-1, 1):
        x0, x1 = (-W / 2, -W / 2 + t) if s < 0 else (W / 2 - t, W / 2)
        p.box(x0, -D / 2, 0.0, x1, D / 2, H - t, m["stone"], r=0.002, seg=1)
    body_y0 = -D / 2 + over
    p.box(-W / 2 + t, body_y0 + 0.08, 0.0, W / 2 - t, D / 2 - 0.08, 0.10, m["black"])
    p.box(-W / 2 + t, body_y0, 0.10, W / 2 - t, D / 2 - 0.02, H - t, m["oak_f"])
    n = 4
    inner = W - 2 * t
    for i in range(n):
        x0 = -inner / 2 + inner * i / n
        # fronts face +y (toward the kitchen run): build them on the back face
        hs = [0.0, 0.25, 0.5, 1.0] if i % 2 == 0 else [0.0, 1.0]
        for a, b in zip(hs[:-1], hs[1:]):
            za, zb = 0.10 + (H - t - 0.10) * a, 0.10 + (H - t - 0.10) * b
            p.box(x0 + 0.003, D / 2 - 0.02, za + 0.003, x0 + inner / n - 0.003, D / 2, zb - 0.003, m["oak_v"], r=0.002, seg=1)
    p.box(0.25, 0.02, H, 1.03, 0.44, H + 0.006, m["black_glass"], r=0.002, seg=1)
    emit(c, f, p, "built_in", support="floor")
    d = Part("island_decor")
    rng = random.Random(5)
    vase(d, -1.05, 0.05, H, 0.30, 0.10, m["ceramic_matte"], "tall")
    branches(d, -1.05, 0.05, H + 0.26, 0.55, rng, m, n=5)
    book_stack(d, -0.6, 0.1, H, 2, rng, m, size=(0.27, 0.22))
    emit(c, f, d, "decor", support="furniture", suffix="_decor")


def b_stools(c, f):
    W, D, H = f["size"]
    m = c.W
    for i in range(f.get("count", 3)):
        x = -W / 2 + W * (i + 0.5) / f.get("count", 3)
        p = Part("stool")
        p.cyl(0, 0, H - 0.04, H, 0.18, m["oak_f"], seg=36)
        for k in range(4):
            a = math.pi / 4 + k * math.pi / 2
            p.tube([(0.11 * math.cos(a), 0.11 * math.sin(a), H - 0.04), (0.17 * math.cos(a), 0.17 * math.sin(a), 0.0)],
                   0.011, m["black"], 8)
        ring = [Vector((0.145 * math.cos(2 * math.pi * k / 24), 0.145 * math.sin(2 * math.pi * k / 24), 0.25)) for k in range(25)]
        p.tube(ring, 0.008, m["black"], 6)
        wx, wy, _ = world(f, x, 0)
        ob = p.obj(c.col, (wx, wy, 0), f.get("rot", 0))
        ob.name = f"F_{f['id']}_{i}"
        U.tag(ob, "furniture", support="floor", room=f["room"])


# ---- office -------------------------------------------------------------------------------------
def b_desk(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("desk")
    p.box(-W / 2, -D / 2, H - 0.03, W / 2, D / 2, H, m["oak_f"], r=0.005, seg=2)
    for s in (-1, 1):
        x = s * (W / 2 - 0.05)
        p.box(x - 0.02, -D / 2 + 0.04, 0.0, x + 0.02, D / 2 - 0.04, H - 0.03, m["oak_f"], r=0.004, seg=1)
    p.box(-W / 2 + 0.07, D / 2 - 0.06, H - 0.12, W / 2 - 0.07, D / 2 - 0.04, H - 0.03, m["oak_f"])
    emit(c, f, p, "furniture", support="floor")
    d = Part("desk_decor")
    d.cbox((-0.05, -0.02, H + 0.008), (0.32, 0.22, 0.016), m["alu"], r=0.004, seg=2, rot=(0, 0, 4))
    book_stack(d, 0.45, 0.12, H, 3, random.Random(2), m)
    d.cyl(0.32, -0.15, H, H + 0.09, 0.04, m["ceramic_white"], seg=20)
    emit(c, f, d, "decor", support="furniture", suffix="_decor")
    # desk lamp
    lp = Part("desklamp")
    bx, by = -0.6, 0.18
    lp.cyl(bx, by, H, H + 0.02, 0.08, m["bronze"], seg=24)
    elbow = (bx, by - 0.02, H + 0.40)
    head = (bx + 0.18, by - 0.25, H + 0.48)
    lp.tube([(bx, by, H + 0.02), elbow], 0.008, m["bronze"], 8)
    lp.tube([elbow, head], 0.007, m["bronze"], 8)
    lp.cyl(head[0], head[1], head[2] - 0.12, head[2], 0.07, m["bronze"], seg=24, r_top=0.03, cap=False)
    ob = emit(c, f, lp, "lamp", support="furniture", suffix="_lamp")
    wx, wy, _ = world(f, head[0], head[1])
    add_light(f"L_{f['id']}_lamp", c.lcol, (wx, wy, head[2] - 0.1), c.watts.get("desk_lamp", 12), radius=0.03, spot=90)


def b_desk_chair(c, f):
    chair(c, f, f"F_{f['id']}", 0, 0, 0, c.W["sage"])


def b_bookshelf(c, f):
    W, D, H = f["size"]
    m = c.W
    rng = random.Random(f.get("seed", 1))
    p = Part("shelf")
    t = 0.025
    p.box(-W / 2, -D / 2, 0.0, W / 2, D / 2, 0.08, m["oak_f"])
    p.box(-W / 2, D / 2 - 0.012, 0.08, W / 2, D / 2, H, m["oak_f"])
    for s in (-1, 1):
        x0 = -W / 2 if s < 0 else W / 2 - t
        p.box(x0, -D / 2, 0.08, x0 + t, D / 2, H, m["oak_f"])
    nb = 3
    inner = W - 2 * t
    bay = (inner - (nb - 1) * t) / nb
    xs = [-W / 2 + t + i * (bay + t) for i in range(nb)]
    for i in range(1, nb):
        p.box(xs[i] - t, -D / 2, 0.08, xs[i], D / 2 - 0.012, H - t, m["oak_f"])
    levels = [0.08 + k * 0.42 for k in range(6)]
    levels[-1] = H - t
    for z in levels[1:]:
        p.box(-W / 2 + t, -D / 2, z, W / 2 - t, D / 2 - 0.012, z + t, m["oak_f"])
    emit(c, f, p, "furniture", support="floor")
    books = Part("books")
    flat = Part("books_flat")
    obj = Part("shelf_objects")
    for li, z in enumerate(levels[:-1]):
        zb = z + (t if li > 0 else 0.0)
        clear = levels[li + 1] - zb - 0.01
        for bi, x0 in enumerate(xs):
            mode = rng.random()
            x = x0 + 0.01
            x_end = x0 + bay - 0.01
            if mode < 0.18:   # a stack and an object
                book_stack(flat, x0 + 0.16, -0.01, zb, rng.randint(3, 5), rng, {"books_flat": m["books_flat"]},
                           size=(0.26, 0.2))
                vase(obj, x0 + bay - 0.14, 0.0, zb, min(0.24, clear - 0.05), 0.06, rng.choice((m["stoneware"], m["ceramic_matte"])),
                     rng.choice(("tall", "jar")))
                continue
            fill = rng.uniform(0.55, 0.95)
            limit = x0 + bay * fill
            while x < limit:
                th = rng.uniform(0.016, 0.045)
                h = min(clear - 0.02, rng.uniform(0.19, 0.31))
                dp = rng.uniform(0.15, 0.24)
                books.box(x, -D / 2 + 0.03, zb, x + th, -D / 2 + 0.03 + dp, zb + h, m["books"], r=0.0015, seg=1)
                x += th + rng.uniform(0.0, 0.003)
            if x < x_end - 0.1 and rng.random() < 0.6:
                # last book leans on the row
                th = rng.uniform(0.02, 0.035)
                h = min(clear - 0.03, rng.uniform(0.2, 0.28))
                a = math.radians(rng.uniform(10, 18))
                px = x + h * math.sin(a) + 0.003
                mtx = (Matrix.Translation((px, 0, zb)) @ Matrix.Rotation(-a, 4, "Y"))
                books.box(0, -D / 2 + 0.03, 0, th, -D / 2 + 0.23, h, m["books"], r=0.0015, seg=1, m=mtx)
                x = px + th + 0.02
            if x < x_end - 0.12 and rng.random() < 0.5:
                vase(obj, (x + x_end) / 2, -0.01, zb, min(0.16, clear - 0.05), 0.045, m["ceramic_white"], "jar")
    for part, sfx in ((books, "_books"), (flat, "_bookstacks"), (obj, "_objects")):
        emit(c, f, part, "decor", support="furniture", suffix=sfx)


# ---- bedrooms -----------------------------------------------------------------------------------
def b_bed(c, f):
    W, D, H = f["size"]
    m = c.W
    hb = f.get("headboard", 1.0)
    p = Part("bed")
    p.box(-W / 2 + 0.08, -D / 2 + 0.08, 0.0, W / 2 - 0.08, D / 2 - 0.15, 0.07, m["black"])
    p.box(-W / 2, -D / 2, 0.07, W / 2, D / 2 - 0.08, 0.28, m["oak_f"], r=0.01, seg=2)
    p.box(-W / 2 - 0.05, D / 2 - 0.08, 0.07, W / 2 + 0.05, D / 2, hb, m["headboard"], r=0.03, seg=3)
    p.box(-W / 2 + 0.02, -D / 2 + 0.02, 0.28, W / 2 - 0.02, D / 2 - 0.10, H - 0.05, m["linen_white"], r=0.04, seg=3)
    # duvet over the mattress, draped past the sides; turned-down fold near the pillows
    p.box(-W / 2 - 0.03, -D / 2 - 0.02, 0.33, W / 2 + 0.03, D / 2 - 0.62, H, m["duvet"], r=0.05, seg=4)
    p.box(-W / 2 - 0.035, D / 2 - 0.80, 0.33, W / 2 + 0.035, D / 2 - 0.58, H + 0.025, m["duvet"], r=0.06, seg=4)
    emit(c, f, p, "furniture", support="floor")
    d = Part("bedding")
    pw = (W - 0.12) / 2
    for s in (-1, 1):
        d.cbox((s * (pw / 2 + 0.02), D / 2 - 0.30, H + 0.13), (pw - 0.02, 0.16, 0.42), m["linen_white"], r=0.07, seg=4,
               rot=(-22, 0, 0))
        d.cbox((s * (pw / 2 - 0.04), D / 2 - 0.46, H + 0.11), (pw * 0.72, 0.14, 0.36), m[f.get("throw", "rust")],
               r=0.06, seg=4, rot=(-28, 0, s * 4))
    th = m[f.get("throw", "rust")]
    y0, y1 = -D / 2 + 0.22, -D / 2 + 0.70
    d.box(-W / 2 - 0.045, y0, H - 0.01, W / 2 + 0.045, y1, H + 0.02, th, r=0.012, seg=2)
    for s in (-1, 1):
        x0 = W / 2 + 0.025 if s > 0 else -W / 2 - 0.055
        d.box(x0, y0, 0.24, x0 + 0.03, y1, H + 0.015, th, r=0.012, seg=2)
    emit(c, f, d, "decor", suffix="_bedding")


def b_nightstand(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("night")
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (W / 2 - 0.04), sy * (D / 2 - 0.04)
            p.box(x - 0.018, y - 0.018, 0.0, x + 0.018, y + 0.018, 0.14, m["oak_f"], r=0.004, seg=1)
    p.box(-W / 2, -D / 2, 0.14, W / 2, D / 2, H, m["oak_f"], r=0.006, seg=2)
    p.box(-W / 2 + 0.02, -D / 2 - 0.004, 0.16, W / 2 - 0.02, -D / 2 + 0.01, 0.28, m["smoked_oak"])
    p.box(-W / 2 + 0.02, -D / 2 - 0.004, 0.32, W / 2 - 0.02, -D / 2 + 0.01, H - 0.03, m["oak_v"], r=0.002, seg=1)
    emit(c, f, p, "furniture", support="floor")
    if f.get("lamp"):
        table_lamp(c, f, 0.0, 0.06, H, "_lamp", scale=0.95)
    d = Part("night_decor")
    book_stack(d, -0.04, -0.12, H, 2, random.Random(sum(map(ord, f["id"]))), m, size=(0.2, 0.14))
    emit(c, f, d, "decor", support="furniture", suffix="_decor")


def b_bench(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("bench")
    for sx in (-1, 1):
        x = sx * (W / 2 - 0.05)
        p.box(x - 0.025, -D / 2 + 0.03, 0.0, x + 0.025, D / 2 - 0.03, H - 0.08, m["oak_f"], r=0.004, seg=1)
    p.box(-W / 2, -D / 2, H - 0.10, W / 2, D / 2, H - 0.07, m["oak_f"], r=0.004, seg=1)
    p.box(-W / 2 + 0.01, -D / 2 + 0.01, H - 0.07, W / 2 - 0.01, D / 2 - 0.01, H, m["headboard"], r=0.025, seg=3)
    emit(c, f, p, "furniture", support="floor")


def b_dresser(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("dresser")
    p.box(-W / 2 + 0.05, -D / 2 + 0.05, 0.0, W / 2 - 0.05, D / 2 - 0.02, 0.10, m["black"])
    p.box(-W / 2, -D / 2 + 0.02, 0.10, W / 2, D / 2, H, m["oak_f"], r=0.004, seg=1)
    for col_i in range(2):
        x0 = -W / 2 + W * col_i / 2
        kitchen_fronts(p, m, x0, x0 + W / 2, 0.10, H - 0.005, -D / 2, "drawers")
    emit(c, f, p, "furniture", support="floor")
    d = Part("dresser_decor")
    rng = random.Random(9)
    vase(d, -0.35, 0.05, H, 0.28, 0.08, m["stoneware"], "tall")
    branches(d, -0.35, 0.05, H + 0.24, 0.45, rng, m, n=3)
    vase(d, 0.25, 0.0, H, 0.07, 0.13, m["ceramic_white"], "bowl")
    emit(c, f, d, "decor", support="furniture", suffix="_decor")


def b_wardrobe(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("wardrobe")
    p.box(-W / 2, -D / 2 + 0.06, 0.0, W / 2, D / 2, 0.08, m["black"])
    p.box(-W / 2, -D / 2 + 0.02, 0.08, W / 2, D / 2, H, m["oak_f"])
    n = max(2, round(W / 0.56))
    for i in range(n):
        x0 = -W / 2 + W * i / n
        x1 = x0 + W / n
        p.box(x0 + 0.002, -D / 2, 0.085, x1 - 0.002, -D / 2 + 0.021, H - 0.004, m["oak_v"], r=0.002, seg=1)
        hx = x1 - 0.04 if i % 2 == 0 else x0 + 0.04
        p.box(hx - 0.007, -D / 2 - 0.03, 0.95, hx + 0.007, -D / 2 - 0.008, 1.35, m["bronze"])
        p.box(hx - 0.007, -D / 2 - 0.02, 0.95, hx + 0.007, -D / 2 + 0.0, 0.965, m["bronze"])
        p.box(hx - 0.007, -D / 2 - 0.02, 1.335, hx + 0.007, -D / 2 + 0.0, 1.35, m["bronze"])
    emit(c, f, p, "built_in", support="floor")


# ---- baths / utility ----------------------------------------------------------------------------
def b_tub(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("tub")
    rim = 0.07
    p.box(-W / 2, -D / 2, 0.0, W / 2, D / 2, H - 0.25, m["enamel"])
    for (x0, y0, x1, y1) in ((-W / 2, -D / 2, W / 2, -D / 2 + rim), (-W / 2, D / 2 - rim, W / 2, D / 2),
                             (-W / 2, -D / 2 + rim, -W / 2 + rim, D / 2 - rim), (W / 2 - rim, -D / 2 + rim, W / 2, D / 2 - rim)):
        p.box(x0, y0, H - 0.25, x1, y1, H, m["enamel"], r=0.01, seg=2)
    p.box(W / 2 - rim - 0.02, D / 2 - 0.02 - 0.0, H + 0.12, W / 2 - rim + 0.0, D / 2, H + 0.14, m["bronze"])
    emit(c, f, p, "furniture", support="floor")


def b_vanity(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("vanity")
    p.box(-W / 2 + 0.05, -D / 2 + 0.06, 0.0, W / 2 - 0.05, D / 2, 0.12, m["black"])
    p.box(-W / 2, -D / 2 + 0.02, 0.12, W / 2, D / 2, H - 0.03, m["oak_f"])
    n = 2 if W < 1.4 else 4
    for i in range(n):
        x0 = -W / 2 + W * i / n
        kitchen_fronts(p, m, x0, x0 + W / n, 0.12, H - 0.03, -D / 2, "door")
    sinks = [-W / 4, W / 4] if f.get("double") else [0.0]
    sw, sd = 0.46, 0.32
    edges = sorted([-W / 2] + [s - sw / 2 for s in sinks] + [s + sw / 2 for s in sinks] + [W / 2])
    for a, b in zip(edges[0::2], edges[1::2]):
        p.box(a, -D / 2 - 0.01, H - 0.03, b, D / 2, H, m["stone"])
    for s in sinks:
        p.box(s - sw / 2, -D / 2 - 0.01, H - 0.03, s + sw / 2, -sd / 2, H, m["stone"])
        p.box(s - sw / 2, sd / 2, H - 0.03, s + sw / 2, D / 2, H, m["stone"])
        p.box(s - sw / 2, -sd / 2, H - 0.16, s + sw / 2, sd / 2, H - 0.15, m["ceramic_white"])
        for (a0, b0, a1, b1) in ((s - sw / 2, -sd / 2, s + sw / 2, -sd / 2 + 0.01), (s - sw / 2, sd / 2 - 0.01, s + sw / 2, sd / 2),
                                 (s - sw / 2, -sd / 2, s - sw / 2 + 0.01, sd / 2), (s + sw / 2 - 0.01, -sd / 2, s + sw / 2, sd / 2)):
            p.box(a0, b0, H - 0.16, a1, b1, H - 0.03, m["ceramic_white"])
        fy = D / 2 - 0.06
        p.tube([(s, fy, H), (s, fy, H + 0.22), (s, fy - 0.06, H + 0.26), (s, fy - 0.14, H + 0.24)], 0.009, m["bronze"], 10)
    p.box(-W / 2, D / 2 - 0.015, H, W / 2, D / 2, H + 0.12, m["stone"])
    emit(c, f, p, "furniture", support="floor")
    mi = Part("mirror")
    mt = f.get("mirror_top", H + 1.15)
    mb = min(H + 0.25, mt - 0.45)
    for s in sinks:
        mi.box(s - 0.3, D / 2 - 0.03, mb, s + 0.3, D / 2 - 0.005, mt, m["bronze"], r=0.004, seg=1)
        mi.box(s - 0.285, D / 2 - 0.035, mb + 0.015, s + 0.285, D / 2 - 0.03, mt - 0.015, m["mirror"])
    emit(c, f, mi, "decor", suffix="_mirror")


def b_toilet(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("toilet")
    p.box(-0.19, D / 2 - 0.18, 0.40, 0.19, D / 2, H, m["ceramic_white"], r=0.03, seg=3)
    p.lathe(0, 0, 0, [(0, 0), (0.13, 0), (0.15, 0.2), (0.18, 0.38), (0.18, 0.40), (0, 0.40)], m["ceramic_white"], seg=28)
    p.box(-0.08, 0.0, 0.0, 0.08, D / 2 - 0.15, 0.36, m["ceramic_white"], r=0.03, seg=2)
    p.box(-0.185, -0.19, 0.40, 0.185, D / 2 - 0.19, 0.425, m["ceramic_white"], r=0.012, seg=2)
    emit(c, f, p, "furniture", support="floor")


def b_shower(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("shower")
    p.box(-W / 2, -D / 2, 0.0, W / 2, D / 2, 0.025, m["stone"])
    gx1 = W / 2 - 0.62
    p.box(-W / 2 + 0.005, -D / 2 + 0.03, 0.025, gx1, -D / 2 + 0.04, H, m["glass"])
    p.box(-W / 2 + 0.005, -D / 2 + 0.025, H - 0.02, gx1, -D / 2 + 0.045, H, m["bronze"])
    p.box(-W / 2 + 0.005, -D / 2 + 0.025, 0.025, gx1, -D / 2 + 0.045, 0.045, m["bronze"])
    p.tube([(0.0, D / 2 - 0.012, 2.05), (0.0, D / 2 - 0.25, 2.1)], 0.01, m["bronze"], 8)
    p.cyl(0.0, D / 2 - 0.25, 2.07, 2.085, 0.11, m["bronze"], seg=24)
    p.box(0.20, D / 2 - 0.012, 1.0, 0.30, D / 2 - 0.002, 1.16, m["bronze"], r=0.003, seg=1)
    emit(c, f, p, "built_in", support="floor")


def b_laundry(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("laundry")
    for s in (-1, 1):
        x = s * W / 4
        p.box(x - 0.30, -D / 2 + 0.02, 0.0, x + 0.30, D / 2 - 0.02, 0.86, m["appliance"], r=0.01, seg=2)
        p.cyl(0, 0, -0.012, 0.0, 0.18, m["steel"], seg=32,
              m=Matrix.Translation((x, -D / 2 + 0.02, 0.45)) @ Matrix.Rotation(-math.pi / 2, 4, "X"))
        p.cyl(0, 0, -0.016, -0.012, 0.15, m["black_glass"], seg=32,
              m=Matrix.Translation((x, -D / 2 + 0.02, 0.45)) @ Matrix.Rotation(-math.pi / 2, 4, "X"))
    p.box(-W / 2, -D / 2, 0.88, W / 2, D / 2, H, m["stone"], r=0.002, seg=1)
    emit(c, f, p, "built_in", support="floor")


def b_water_heater(c, f):
    W, D, H = f["size"]
    m = c.W
    p = Part("wh")
    p.cyl(0, 0, 0.0, H, W / 2, m["appliance"], seg=32)
    for s in (-1, 1):
        p.cyl(s * 0.08, 0, H, c.ceiling(f["room"]) - 0.002, 0.012, m["steel"], seg=8)
    emit(c, f, p, "furniture", support="floor")


BUILDERS = {
    "rug": b_rug, "sofa": b_sofa, "lounge_chair": b_lounge_chair, "coffee_table": b_coffee_table,
    "side_table": b_side_table, "floor_lamp": b_floor_lamp, "credenza": b_credenza, "art": b_art,
    "potted_tree": b_potted, "potted_plant": b_potted, "dining_table": b_dining_table, "pendants": b_pendants,
    "kitchen_run": b_kitchen_run, "tall_units": b_tall_units, "island": b_island, "stools": b_stools,
    "desk": b_desk, "desk_chair": b_desk_chair, "bookshelf": b_bookshelf, "bed": b_bed,
    "nightstand": b_nightstand, "bench": b_bench, "dresser": b_dresser, "wardrobe": b_wardrobe,
    "tub": b_tub, "vanity": b_vanity, "toilet": b_toilet, "shower": b_shower, "laundry": b_laundry,
    "water_heater": b_water_heater,
}


# ------------------------------------------------------------------------------------------------
# recessed and soffit downlights
def _grid(poly, spacing, inset=0.6):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    x0, x1, y0, y1 = min(xs) + inset, max(xs) - inset, min(ys) + inset, max(ys) - inset
    nx = max(1, int(round((x1 - x0) / spacing)) + 1)
    ny = max(1, int(round((y1 - y0) / spacing)) + 1)
    pts = []
    for i in range(nx):
        for j in range(ny):
            x = (x0 + x1) / 2 if nx == 1 else x0 + (x1 - x0) * i / (nx - 1)
            y = (y0 + y1) / 2 if ny == 1 else y0 + (y1 - y0) * j / (ny - 1)
            pts.append((x, y))
    return pts


def build_downlights(c):
    cfg = c.spec.get("lights", {})
    W = c.W
    sp = cfg.get("downlight_spacing", 1.9)
    fixtures = []
    for rid in cfg.get("downlight_rooms", []):
        r = c.rooms[rid]
        pts = _grid(r["poly"], sp, inset=0.9 if rid == "great_room" else 0.8)
        if rid == "corridor":
            xs = [p[0] for p in r["poly"]]
            pts = [((min(xs) + max(xs)) / 2, y) for y in (-0.8, -2.9, -5.0, -6.6)]
        if rid == "great_room":     # pendants cover dining and island; keep cans on the living side + edges
            pts = [p for p in pts if not (9.4 < p[0] < 17.0 and 2.4 < p[1] < 4.8)]
        z = r["ceiling"]
        for i, (x, y) in enumerate(pts):
            fixtures.append((x, y, z))
            add_light(f"L_can_{rid}_{i}", c.lcol, (x, y, z - 0.03), c.watts.get("downlight", 12), radius=0.03, spot=110,
                      group="can")
    roof_z = c.spec["roof"]["z_bottom"]
    for i, (x, y) in enumerate(cfg.get("exterior_downlights", [])):
        fixtures.append((x, y, roof_z))
        add_light(f"L_soffit_{i}", c.lcol, (x, y, roof_z - 0.03), c.watts.get("exterior", 18), radius=0.03, spot=100,
                  group="soffit")
    p = Part("downlights")
    for (x, y, z) in fixtures:
        p.cyl(x, y, z - 0.004, z - 0.0005, 0.055, W["black"], seg=24, cap=True)
        p.cyl(x, y, z - 0.0055, z - 0.004, 0.04, W["emitter_can"], seg=24)
    ob = p.obj(c.lcol, (0, 0, 0), 0)
    ob.name = "Downlight_fixtures"
    U.tag(ob, "fixture")


# ------------------------------------------------------------------------------------------------
def build(spec, mats):
    col = U.collection("Furniture")
    lcol = U.collection("InteriorLights")
    W = furniture_materials(mats)
    bark = bpy.data.materials.get("BarkPale")
    if bark:
        W["bark"] = bark
    KELVIN[0] = spec.get("lights", {}).get("kelvin", 3000)
    c = Ctx(spec, W, col, lcol)
    n = 0
    for f in spec.get("furniture", []):
        fn = BUILDERS.get(f["type"])
        if fn is None:
            print(f"furniture: no builder for type {f['type']} ({f['id']})")
            continue
        fn(c, f)
        n += 1
    build_downlights(c)
    set_interior_lights(False)
    print(f"furniture: {n} spec items -> {len(col.objects)} objects, "
          f"{sum(1 for o in lcol.objects if o.type == 'LIGHT')} lights")
    return col
