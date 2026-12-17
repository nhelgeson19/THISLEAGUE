"""Sun + physical sky. Golden hour and dusk presets come from spec['sun']."""
import math

import bpy
from mathutils import Vector

import bl_util as U
import spec_lib as S

PRESETS = {
    # sun lamp strength (W/m2), sky strength multiplier, sun colour temperature (K), exposure
    "golden": {"sun_strength": 4.2, "sky_strength": 0.32, "sun_kelvin": 3300, "exposure": 0.0},
    "dusk": {"sun_strength": 0.0, "sky_strength": 0.55, "sun_kelvin": 3000, "exposure": 0.6},
    "day": {"sun_strength": 4.0, "sky_strength": 0.3, "sun_kelvin": 5500, "exposure": -0.3},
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
    sky.aerosol_density = 1.6                  # a little Bay Area haze warms the horizon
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

    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = p["exposure"]
    return sun
