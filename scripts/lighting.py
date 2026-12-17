"""Sun + physical sky. Golden hour and dusk presets come from spec['sun']."""
import math

import bpy
from mathutils import Vector

import bl_util as U
import spec_lib as S

PRESETS = {
    # sun lamp strength (W/m2), sky strength multiplier, sun colour temperature (K), exposure
    "golden": {"sun_strength": 5.2, "sky_strength": 0.26, "sun_kelvin": 2700, "exposure": 0.0, "wb": 7000, "aerosol": 3.0},
    "dusk": {"sun_strength": 0.0, "sky_strength": 0.55, "sun_kelvin": 3000, "exposure": 0.6, "wb": 6500, "aerosol": 2.0},
    "day": {"sun_strength": 4.0, "sky_strength": 0.3, "sun_kelvin": 5500, "exposure": -0.3, "wb": 6500, "aerosol": 1.0},
}


def kelvin_rgb(k):
    """Approximate blackbody colour (Tanner Helland fit), linearized."""
    t = k / 100.0
    if t <= 66:
        r = 255
        g = 99.4708025861 * math.log(t) - 161.1195681661
        b = 0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307
    else:
        r = 329.698727446 * ((t - 60) ** -0.1332047592)
        g = 288.1221695283 * ((t - 60) ** -0.0755148492)
        b = 255
    c = [max(0, min(255, v)) / 255.0 for v in (r, g, b)]
    return tuple(v ** 2.2 for v in c)


def build(spec, mode="golden"):
    sc = bpy.context.scene
    p = PRESETS[mode]
    sun_cfg = spec["sun"]["dusk" if mode == "dusk" else "golden"]
    az, el = sun_cfg["azimuth_deg"], sun_cfg["elevation_deg"]

    world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    sc.world = world
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_disc = False                       # the sun lamp provides the disc's light
    sky.sun_elevation = math.radians(max(el, -6.0))
    sky.sun_rotation = math.radians(az)        # verified: rotation == compass azimuth
    sky.altitude = 30.0
    sky.air_density = 1.0
    sky.aerosol_density = p["aerosol"]         # Bay Area haze warms the horizon
    sky.ozone_density = 1.0
    nt.links.new(sky.outputs[0], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = p["sky_strength"]
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    world["hv_mode"] = mode

    old = bpy.data.objects.get("Sun")
    if old:
        bpy.data.objects.remove(old, do_unlink=True)
    col = U.collection("Lighting")
    ld = bpy.data.lights.new("Sun", "SUN")
    ld.energy = p["sun_strength"] if el > -0.5 else 0.0
    ld.color = kelvin_rgb(p["sun_kelvin"])
    ld.angle = math.radians(0.6)
    sun = bpy.data.objects.new("Sun", ld)
    col.objects.link(sun)
    sv = Vector(S.sun_vector(az, el))
    sun.rotation_euler = sv.to_track_quat("Z", "Y").to_euler()
    sun.hide_render = ld.energy == 0.0
    U.tag(sun, "light")

    build_portals(spec)
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = p["exposure"]
    sc.view_settings.use_white_balance = True
    sc.view_settings.white_balance_temperature = p["wb"]
    return sun


def build_portals(spec, min_area=1.2):
    """Cycles light portals in the larger exterior openings: they tell the sampler where sky light
    enters, which cuts interior noise a lot at low sample counts."""
    import architecture as A
    from mathutils import Matrix
    col = U.collection("Lighting")
    for ob in [o for o in col.objects if o.get("hv_kind") == "portal"]:
        bpy.data.objects.remove(ob, do_unlink=True)
    walls = S.by_id(spec["walls"])
    for o in spec["openings"]:
        if o["type"] not in ("window", "slider") or walls[o["wall"]]["kind"] != "exterior":
            continue
        W, H = o["range"][1] - o["range"][0], o["head"] - o["sill"]
        if W * H < min_area:
            continue
        f = S.opening_frame(spec, o)
        out = Vector((f["normal"][0], f["normal"][1], 0)) * A._outside_sign(spec, o, f)
        cx, cy = f["center"]
        th = f["thickness"]
        c = Vector((cx, cy, (o["sill"] + o["head"]) / 2)) - out * (th / 2 + 0.01)
        up = Vector((0, 0, 1))
        X = up.cross(out)
        m = Matrix.Identity(4)
        for i in range(3):
            m[i][0], m[i][1], m[i][2], m[i][3] = X[i], up[i], out[i], c[i]
        ld = bpy.data.lights.new(f"Portal_{o['id']}", "AREA")
        ld.shape = "RECTANGLE"
        ld.size, ld.size_y = W, H
        ld.cycles.is_portal = True
        ob = bpy.data.objects.new(f"Portal_{o['id']}", ld)
        col.objects.link(ob)
        ob.matrix_world = m
        U.tag(ob, "portal")
