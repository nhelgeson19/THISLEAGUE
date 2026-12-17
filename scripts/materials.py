"""Procedural material library (no downloaded textures; Poly Haven is blocked here).

Every texture is driven by world position or object coordinates so it stays continuous across
separate wall objects and needs no UVs."""
import bpy


class NB:
    """Tiny node-tree builder."""

    def __init__(self, mat):
        self.nt = mat.node_tree
        self.nt.nodes.clear()
        self.out = self.nt.nodes.new("ShaderNodeOutputMaterial")

    def n(self, kind, **inputs):
        node = self.nt.nodes.new(kind)
        for k, v in inputs.items():
            if k.startswith("_"):
                setattr(node, k[1:], v)
            else:
                self.set(node, k.replace("_", " "), v)
        return node

    def set(self, node, key, v):
        sock = node.inputs[key]
        if hasattr(v, "is_linked") or hasattr(v, "links"):  # a socket
            self.nt.links.new(v, sock)
        elif isinstance(v, tuple) and len(v) == 3 and sock.type == "RGBA":
            sock.default_value = (*v, 1.0)
        else:
            sock.default_value = v

    def link(self, a, b):
        self.nt.links.new(a, b)

    def math(self, op, a, b=0.0, clamp=False):
        m = self.n("ShaderNodeMath", _operation=op, _use_clamp=clamp)
        for i, v in enumerate((a, b)):
            if hasattr(v, "links") or hasattr(v, "is_linked"):
                self.link(v, m.inputs[i])
            else:
                m.inputs[i].default_value = v
        return m.outputs[0]

    def mix_rgb(self, fac, a, b, blend="MIX"):
        m = self.n("ShaderNodeMix", _data_type="RGBA", _blend_type=blend)
        self.set(m, 0, fac) if not hasattr(fac, "links") else self.link(fac, m.inputs[0])
        for sock_i, v in ((6, a), (7, b)):
            if hasattr(v, "links") or hasattr(v, "is_linked"):
                self.link(v, m.inputs[sock_i])
            else:
                m.inputs[sock_i].default_value = (*v, 1.0)
        return m.outputs[2]

    def ramp(self, fac, stops):
        r = self.n("ShaderNodeValToRGB")
        self.link(fac, r.inputs[0])
        els = r.color_ramp.elements
        while len(els) > 2:
            els.remove(els[-1])
        for i, (pos, col) in enumerate(stops):
            e = els[i] if i < 2 else els.new(pos)
            e.position = pos
            e.color = (*col, 1.0)
        return r.outputs[0]

    def position(self):
        return self.n("ShaderNodeNewGeometry").outputs["Position"]

    def coords(self, kind="Object"):
        return self.n("ShaderNodeTexCoord").outputs[kind]

    def bump(self, height, strength, distance=0.01, normal=None):
        b = self.n("ShaderNodeBump", Strength=strength, Distance=distance)
        self.link(height, b.inputs["Height"])
        if normal is not None:
            self.link(normal, b.inputs["Normal"])
        return b.outputs[0]

    def principled(self, **kw):
        p = self.n("ShaderNodeBsdfPrincipled")
        for k, v in kw.items():
            self.set(p, k.replace("_", " "), v)
        self.link(p.outputs[0], self.out.inputs["Surface"])
        return p


def new(name):
    m = bpy.data.materials.new(name)
    return m, NB(m)


# ------------------------------------------------------------------------------------------------
def plaster(name="Plaster", base=(0.80, 0.775, 0.735), rough=0.88, bump=0.06):
    m, b = new(name)
    pos = b.position()
    big = b.n("ShaderNodeTexNoise", Vector=pos, Scale=0.9, Detail=4.0, Roughness=0.55)
    fine = b.n("ShaderNodeTexNoise", Vector=pos, Scale=55.0, Detail=10.0, Roughness=0.65)
    trowel = b.n("ShaderNodeTexNoise", Vector=pos, Scale=6.0, Detail=6.0, Roughness=0.6, Distortion=0.6)
    col = b.ramp(big.outputs["Fac"], [(0.3, tuple(c * 0.975 for c in base)), (0.7, tuple(min(1, c * 1.02) for c in base))])
    h = b.math("ADD", b.math("MULTIPLY", fine.outputs["Fac"], 0.55), b.math("MULTIPLY", trowel.outputs["Fac"], 0.45))
    r = b.math("ADD", rough - 0.06, b.math("MULTIPLY", trowel.outputs["Fac"], 0.12))
    b.principled(Base_Color=col, Roughness=r, Normal=b.bump(h, bump, 0.004))
    return m


def concrete_floor():
    m, b = new("PolishedConcrete")
    pos = b.position()
    mottle = b.n("ShaderNodeTexNoise", Vector=pos, Scale=0.45, Detail=6.0, Roughness=0.6)
    cloud = b.n("ShaderNodeTexNoise", Vector=pos, Scale=2.2, Detail=8.0, Roughness=0.62, Distortion=0.3)
    speck = b.n("ShaderNodeTexVoronoi", Vector=pos, Scale=260.0, Randomness=1.0)
    fac = b.math("ADD", b.math("MULTIPLY", mottle.outputs["Fac"], 0.6), b.math("MULTIPLY", cloud.outputs["Fac"], 0.4))
    col = b.ramp(fac, [(0.32, (0.315, 0.305, 0.29)), (0.5, (0.40, 0.39, 0.37)), (0.72, (0.47, 0.455, 0.43))])
    # aggregate specks: a few light/dark cells exposed by polishing
    sp = b.ramp(speck.outputs["Distance"], [(0.0, (1, 1, 1)), (0.10, (0, 0, 0))])
    spc = b.n("ShaderNodeTexWhiteNoise", Vector=speck.outputs["Position"], _noise_dimensions="3D")
    spk = b.math("MULTIPLY", b.math("MULTIPLY", sp, b.math("GREATER_THAN", spc.outputs["Value"], 0.82)), 0.35)
    col = b.mix_rgb(spk, col, (0.62, 0.60, 0.57))
    # saw-cut control joints every 3.6 m (x) and 3.0 m (y), 4 mm wide, very low contrast
    sep = b.n("ShaderNodeSeparateXYZ")
    b.link(pos, sep.inputs[0])
    jx = b.math("LESS_THAN", b.math("PINGPONG", b.math("ADD", sep.outputs["X"], 0.0), 1.8), 0.002)
    jy = b.math("LESS_THAN", b.math("PINGPONG", b.math("ADD", sep.outputs["Y"], 0.3), 1.5), 0.002)
    joint = b.math("MAXIMUM", jx, jy)
    col = b.mix_rgb(b.math("MULTIPLY", joint, 0.55), col, (0.12, 0.115, 0.11))
    rough = b.math("ADD", 0.13, b.math("MULTIPLY", cloud.outputs["Fac"], 0.18))
    rough = b.math("ADD", rough, b.math("MULTIPLY", joint, 0.5))
    hgt = b.math("MULTIPLY", joint, -1.0)
    b.principled(Base_Color=col, Roughness=rough, Coat_Weight=0.25, Coat_Roughness=0.08,
                 Normal=b.bump(hgt, 0.4, 0.003))
    return m


def oak(name="WhiteOak", light=(0.66, 0.52, 0.36), dark=(0.47, 0.34, 0.215), rough=0.48,
        scale=1.0, boards=None, axis="X", coord="Object"):
    """Rift-sawn white oak: straight grain along `axis`, with ray fleck and per-board tint.
    boards: (board_width_m, gap_m, across_axis) to cut planks (used for the soffit)."""
    m, b = new(name)
    co = b.coords(coord) if coord != "World" else b.position()
    mp = b.n("ShaderNodeMapping")
    b.link(co, mp.inputs["Vector"])
    # stretch along grain
    if axis == "Y":
        mp.inputs["Scale"].default_value = (1.0 * scale, 0.12 * scale, 1.0 * scale)
    else:
        mp.inputs["Scale"].default_value = (0.12 * scale, 1.0 * scale, 1.0 * scale)
    v = mp.outputs[0]
    warp = b.n("ShaderNodeTexNoise", Vector=v, Scale=3.0, Detail=3.0)
    # growth rings around the grain axis: straight grain on every face parallel to the axis (a band
    # texture along one cross axis is constant on faces perpendicular to it and shows only noise)
    grain = b.n("ShaderNodeTexWave", Vector=v, _wave_type="RINGS", _rings_direction=axis,
                Scale=42.0, Distortion=3.0, Detail=3.0, Detail_Scale=1.5)
    fine = b.n("ShaderNodeTexNoise", Vector=v, Scale=180.0, Detail=4.0)
    fleck = b.n("ShaderNodeTexVoronoi", Vector=v, Scale=90.0, _feature="F1")
    g = b.math("POWER", grain.outputs["Fac"], 2.2)
    fac = b.math("ADD", b.math("MULTIPLY", g, 0.55), b.math("MULTIPLY", warp.outputs["Fac"], 0.35))
    fac = b.math("ADD", fac, b.math("MULTIPLY", fine.outputs["Fac"], 0.12))
    col = b.ramp(fac, [(0.25, light), (0.75, dark)])
    fl = b.math("LESS_THAN", fleck.outputs["Distance"], 0.06)
    col = b.mix_rgb(b.math("MULTIPLY", fl, 0.25), col, tuple(min(1, c * 1.15) for c in light))
    hgt = b.math("ADD", b.math("MULTIPLY", g, 0.6), b.math("MULTIPLY", fine.outputs["Fac"], 0.4))
    normal_h = hgt
    if boards:
        bw, gap, across = boards
        sep = b.n("ShaderNodeSeparateXYZ")
        b.link(b.position(), sep.inputs[0])
        t = sep.outputs[across]
        u = b.math("DIVIDE", t, bw)
        frac = b.math("FRACT", u)
        is_gap = b.math("LESS_THAN", frac, gap / bw)
        idx = b.math("FLOOR", u)
        wn = b.n("ShaderNodeTexWhiteNoise", _noise_dimensions="1D")
        b.link(idx, wn.inputs["W"])
        tint = b.math("ADD", 0.9, b.math("MULTIPLY", wn.outputs["Value"], 0.2))
        tinted = b.n("ShaderNodeMix", _data_type="RGBA", _blend_type="MULTIPLY")
        tinted.inputs[0].default_value = 1.0
        b.link(col, tinted.inputs[6])
        cc = b.n("ShaderNodeCombineXYZ")
        for k in ("X", "Y", "Z"):
            b.link(tint, cc.inputs[k])
        b.link(cc.outputs[0], tinted.inputs[7])
        col = b.mix_rgb(is_gap, tinted.outputs[2], (0.05, 0.035, 0.025))
        normal_h = b.math("SUBTRACT", hgt, b.math("MULTIPLY", is_gap, 3.0))
    b.principled(Base_Color=col, Roughness=b.math("ADD", rough, b.math("MULTIPLY", g, 0.08)),
                 Normal=b.bump(normal_h, 0.12, 0.002), Coat_Weight=0.08, Coat_Roughness=0.3)
    return m


def _vm(b, op, a, c=None, scale=None):
    """Vector math node; a/c are sockets or 3-tuples, scale a socket or float."""
    n = b.n("ShaderNodeVectorMath", _operation=op)
    for i, v in ((0, a), (1, c)):
        if v is None:
            continue
        if hasattr(v, "links") or hasattr(v, "is_linked"):
            b.link(v, n.inputs[i])
        else:
            n.inputs[i].default_value = v
    if scale is not None:
        if hasattr(scale, "links") or hasattr(scale, "is_linked"):
            b.link(scale, n.inputs["Scale"])
        else:
            n.inputs["Scale"].default_value = scale
    return n


def oak_grain(name, light, dark, rough=0.42, default_axis=(1.0, 0.0, 0.0), ring=75.0, streak=24.0):
    """White oak for furniture: the grain runs along each piece's long side.

    The direction comes from the per-face "grain" attribute (object space) that furniture.Part
    writes; faces without it fall back to default_axis. Growth rings are concentric about that
    axis through the object origin, so long faces show straight latewood lines; colour streaks are
    noise stretched ~10x along the grain, which is what reads as wood at room distance."""
    m, b = new(name)
    co = b.coords("Object")
    at = b.n("ShaderNodeAttribute", _attribute_type="GEOMETRY", _attribute_name="grain")
    av = at.outputs["Vector"]
    has = b.math("GREATER_THAN", _vm(b, "LENGTH", av).outputs["Value"], 0.5)
    g = _vm(b, "ADD", _vm(b, "SCALE", av, scale=has).outputs["Vector"],
            _vm(b, "SCALE", default_axis, scale=b.math("SUBTRACT", 1.0, has)).outputs["Vector"]).outputs["Vector"]
    along = _vm(b, "DOT_PRODUCT", co, g).outputs["Value"]
    alongv = _vm(b, "SCALE", g, scale=along).outputs["Vector"]
    perp = _vm(b, "SUBTRACT", co, alongv).outputs["Vector"]
    r = _vm(b, "LENGTH", perp).outputs["Value"]
    sq = _vm(b, "ADD", perp, _vm(b, "SCALE", alongv, scale=0.1).outputs["Vector"]).outputs["Vector"]
    warp = b.n("ShaderNodeTexNoise", Vector=sq, Scale=5.0, Detail=3.0)
    stk = b.n("ShaderNodeTexNoise", Vector=sq, Scale=streak, Detail=4.0, Roughness=0.55)
    fine = b.n("ShaderNodeTexNoise", Vector=sq, Scale=240.0, Detail=3.0)
    fleck = b.n("ShaderNodeTexVoronoi", Vector=sq, Scale=110.0, _feature="F1")
    rd = b.math("ADD", b.math("MULTIPLY", r, ring), b.math("MULTIPLY", warp.outputs["Fac"], 3.0))
    wave = b.math("ADD", 0.5, b.math("MULTIPLY", b.math("SINE", b.math("MULTIPLY", rd, 6.2832)), 0.5))
    line = b.math("POWER", wave, 6.0)
    fac = b.math("ADD", b.math("MULTIPLY", stk.outputs["Fac"], 0.66), b.math("MULTIPLY", line, 0.16))
    fac = b.math("ADD", fac, b.math("MULTIPLY", fine.outputs["Fac"], 0.12))
    col = b.ramp(fac, [(0.32, light), (0.68, dark)])
    fl = b.math("LESS_THAN", fleck.outputs["Distance"], 0.05)
    col = b.mix_rgb(b.math("MULTIPLY", fl, 0.3), col, tuple(min(1, c * 1.15) for c in light))
    # each object's boards come from a slightly different log
    oi = b.n("ShaderNodeObjectInfo")
    tint = b.math("ADD", 0.94, b.math("MULTIPLY", oi.outputs["Random"], 0.12))
    tn = b.n("ShaderNodeMix", _data_type="RGBA", _blend_type="MULTIPLY")
    tn.inputs[0].default_value = 1.0
    b.link(col, tn.inputs[6])
    cc = b.n("ShaderNodeCombineXYZ")
    for k in ("X", "Y", "Z"):
        b.link(tint, cc.inputs[k])
    b.link(cc.outputs[0], tn.inputs[7])
    hgt = b.math("ADD", b.math("MULTIPLY", line, 0.6), b.math("MULTIPLY", fine.outputs["Fac"], 0.4))
    b.principled(Base_Color=tn.outputs[2], Roughness=b.math("ADD", rough, b.math("MULTIPLY", line, 0.08)),
                 Normal=b.bump(hgt, 0.10, 0.002), Coat_Weight=0.08, Coat_Roughness=0.3)
    return m


def metal(name, base, rough=0.35, metallic=0.85, noise=0.04):
    m, b = new(name)
    pos = b.position()
    nz = b.n("ShaderNodeTexNoise", Vector=pos, Scale=8.0, Detail=6.0)
    r = b.math("ADD", rough - noise / 2, b.math("MULTIPLY", nz.outputs["Fac"], noise))
    b.principled(Base_Color=base, Metallic=metallic, Roughness=r)
    return m


def glass():
    m = bpy.data.materials.new("Glass")
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    g = nt.nodes.new("ShaderNodeBsdfGlass")
    g.inputs["Color"].default_value = (0.93, 0.965, 0.955, 1)
    g.inputs["IOR"].default_value = 1.5
    g.inputs["Roughness"].default_value = 0.0
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr.inputs["Color"].default_value = (0.92, 0.95, 0.94, 1)
    lp = nt.nodes.new("ShaderNodeLightPath")
    mx = nt.nodes.new("ShaderNodeMath")
    mx.operation = "MAXIMUM"
    nt.links.new(lp.outputs["Is Shadow Ray"], mx.inputs[0])
    nt.links.new(lp.outputs["Is Diffuse Ray"], mx.inputs[1])
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(mx.outputs[0], mix.inputs["Fac"])
    nt.links.new(g.outputs[0], mix.inputs[1])
    nt.links.new(tr.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    return m


def gravel():
    m, b = new("Gravel")
    pos = b.position()
    mp = b.n("ShaderNodeMapping")
    b.link(pos, mp.inputs["Vector"])
    mp.inputs["Scale"].default_value = (1, 1, 3.0)
    v1 = b.n("ShaderNodeTexVoronoi", Vector=mp.outputs[0], Scale=70.0, _feature="SMOOTH_F1", Smoothness=0.3)
    v2 = b.n("ShaderNodeTexVoronoi", Vector=mp.outputs[0], Scale=150.0)
    wn = b.n("ShaderNodeTexWhiteNoise", Vector=v1.outputs["Position"], _noise_dimensions="3D")
    big = b.n("ShaderNodeTexNoise", Vector=pos, Scale=0.7, Detail=4.0)
    col = b.ramp(wn.outputs["Value"], [(0.0, (0.43, 0.39, 0.33)), (0.5, (0.62, 0.58, 0.51)), (1.0, (0.78, 0.75, 0.69))])
    col = b.mix_rgb(b.math("MULTIPLY", big.outputs["Fac"], 0.35), col, (0.50, 0.45, 0.37))
    # dark crevices between stones
    crev = b.math("SUBTRACT", 1.0, b.ramp(v1.outputs["Distance"], [(0.0, (0, 0, 0)), (0.55, (1, 1, 1))]))
    col = b.mix_rgb(b.math("MULTIPLY", b.math("SUBTRACT", 1.0, crev), 0.55), col, (0.16, 0.14, 0.12))
    h = b.math("ADD", b.math("SUBTRACT", 1.0, v1.outputs["Distance"]), b.math("MULTIPLY", b.math("SUBTRACT", 1.0, v2.outputs["Distance"]), 0.35))
    b.principled(Base_Color=col, Roughness=0.86, Normal=b.bump(h, 0.9, 0.012))
    return m


def pavers(name="ConcretePavers", base=(0.58, 0.565, 0.53), size=(1.2, 0.6), joint=0.008):
    m, b = new(name)
    pos = b.position()
    sep = b.n("ShaderNodeSeparateXYZ")
    b.link(pos, sep.inputs[0])
    u = b.math("DIVIDE", sep.outputs["X"], size[0])
    v = b.math("DIVIDE", sep.outputs["Y"], size[1])
    row = b.math("FLOOR", v)
    u = b.math("ADD", u, b.math("MULTIPLY", b.math("MODULO", row, 2.0), 0.5))  # running bond
    gx = b.math("LESS_THAN", b.math("FRACT", u), joint / size[0])
    gy = b.math("LESS_THAN", b.math("FRACT", v), joint / size[1])
    g = b.math("MAXIMUM", gx, gy)
    cid = b.n("ShaderNodeCombineXYZ")
    b.link(b.math("FLOOR", u), cid.inputs["X"])
    b.link(row, cid.inputs["Y"])
    wn = b.n("ShaderNodeTexWhiteNoise", Vector=cid.outputs[0], _noise_dimensions="3D")
    nz = b.n("ShaderNodeTexNoise", Vector=pos, Scale=3.0, Detail=8.0)
    fine = b.n("ShaderNodeTexNoise", Vector=pos, Scale=90.0, Detail=6.0)
    f = b.math("ADD", b.math("MULTIPLY", wn.outputs["Value"], 0.5), b.math("MULTIPLY", nz.outputs["Fac"], 0.5))
    col = b.ramp(f, [(0.2, tuple(c * 0.9 for c in base)), (0.8, tuple(min(1, c * 1.06) for c in base))])
    col = b.mix_rgb(g, col, (0.22, 0.21, 0.19))
    h = b.math("SUBTRACT", b.math("MULTIPLY", fine.outputs["Fac"], 0.3), g)
    b.principled(Base_Color=col, Roughness=b.math("ADD", 0.72, b.math("MULTIPLY", nz.outputs["Fac"], 0.12)),
                 Normal=b.bump(h, 0.35, 0.004))
    return m


def asphalt():
    m, b = new("Asphalt")
    pos = b.position()
    v = b.n("ShaderNodeTexVoronoi", Vector=pos, Scale=300.0)
    nz = b.n("ShaderNodeTexNoise", Vector=pos, Scale=1.0, Detail=6.0)
    col = b.ramp(nz.outputs["Fac"], [(0.3, (0.055, 0.055, 0.058)), (0.7, (0.09, 0.088, 0.085))])
    col = b.mix_rgb(b.math("MULTIPLY", b.math("LESS_THAN", v.outputs["Distance"], 0.12), 0.4), col, (0.25, 0.24, 0.23))
    b.principled(Base_Color=col, Roughness=0.9, Normal=b.bump(v.outputs["Distance"], 0.3, 0.003))
    return m


def dry_ground():
    """Context ground beyond the garden: summer-dry Northern California grass and soil."""
    m, b = new("DryGround")
    pos = b.position()
    big = b.n("ShaderNodeTexNoise", Vector=pos, Scale=0.08, Detail=6.0, Roughness=0.6)
    mid = b.n("ShaderNodeTexNoise", Vector=pos, Scale=0.9, Detail=8.0)
    fine = b.n("ShaderNodeTexNoise", Vector=pos, Scale=60.0, Detail=4.0)
    f = b.math("ADD", b.math("MULTIPLY", big.outputs["Fac"], 0.6), b.math("MULTIPLY", mid.outputs["Fac"], 0.4))
    col = b.ramp(f, [(0.3, (0.24, 0.20, 0.12)), (0.5, (0.40, 0.32, 0.17)), (0.7, (0.47, 0.39, 0.22))])
    col = b.mix_rgb(b.math("MULTIPLY", fine.outputs["Fac"], 0.3), col, (0.22, 0.18, 0.10))
    b.principled(Base_Color=col, Roughness=0.95, Normal=b.bump(fine.outputs["Fac"], 0.5, 0.01))
    return m


def soil():
    m, b = new("MulchSoil")
    pos = b.position()
    v = b.n("ShaderNodeTexVoronoi", Vector=pos, Scale=45.0)
    nz = b.n("ShaderNodeTexNoise", Vector=pos, Scale=8.0, Detail=8.0)
    col = b.ramp(nz.outputs["Fac"], [(0.3, (0.11, 0.08, 0.055)), (0.7, (0.22, 0.16, 0.10))])
    b.principled(Base_Color=col, Roughness=0.95, Normal=b.bump(v.outputs["Distance"], 0.6, 0.01))
    return m


def simple(name, base, rough=0.5, metallic=0.0, **kw):
    m, b = new(name)
    b.principled(Base_Color=base, Roughness=rough, Metallic=metallic, **kw)
    return m


def build_all():
    bronze = metal("DarkBronze", (0.085, 0.062, 0.045), 0.32, 0.8)
    return {
        "plaster": plaster(),
        "ceiling": plaster("Ceiling", base=(0.83, 0.815, 0.785), rough=0.92, bump=0.02),
        "concrete_floor": concrete_floor(),
        "roof_membrane": simple("RoofMembrane", (0.32, 0.32, 0.31), 0.85),
        "soffit": oak("OakSoffit", light=(0.62, 0.48, 0.33), dark=(0.43, 0.31, 0.20), coord="World",
                      boards=(0.14, 0.008, "Y"), rough=0.55),
        "fascia": bronze,
        "bronze": bronze,
        "glass": glass(),
        # door leaves: vertical grain (local Z of each leaf). Ring grain about the leaf's width axis
        # read as corrugated stripes when the tour passes the open front door at a grazing angle.
        "oak": oak_grain("OakDoor", light=(0.66, 0.52, 0.36), dark=(0.45, 0.335, 0.22), rough=0.45,
                         default_axis=(0.0, 0.0, 1.0)),
        "oak_exterior": oak("OakExterior", light=(0.56, 0.45, 0.33), dark=(0.40, 0.31, 0.22), axis="Y", coord="World", rough=0.6),
        "ground": dry_ground(),
        "gravel": gravel(),
        "paver": pavers(),
        "sidewalk": pavers("Sidewalk", base=(0.62, 0.61, 0.58), size=(1.5, 1.5), joint=0.01),
        "asphalt": asphalt(),
        "soil": soil(),
    }
