"""Named cameras from spec['cameras']. Perspective cameras are kept level (two-point
perspective) and framed with lens shift, the way architectural photographers shoot."""
import math

import bpy
from mathutils import Vector

import bl_util as U


def make_camera(name, cfg, col):
    cd = bpy.data.cameras.new(name)
    ob = bpy.data.objects.new(f"CAM_{name}", cd)
    col.objects.link(ob)
    pos = Vector(cfg["pos"])
    tgt = Vector(cfg["target"])
    ob.location = pos
    cd.clip_start = 0.05
    cd.clip_end = 400
    if cfg.get("ortho"):
        cd.type = "ORTHO"
        cd.ortho_scale = cfg["ortho_scale"]
        ob.rotation_euler = U.look_at_euler(pos, tgt)
        if abs((tgt - pos).normalized().z) > 0.99:
            ob.rotation_euler = (0, 0, 0)
    else:
        cd.lens = cfg["lens"]
        cd.sensor_width = 36
        cd.sensor_fit = "HORIZONTAL"
        d = tgt - pos
        if cfg.get("level", True):
            yaw = math.atan2(d.y, d.x) - math.pi / 2
            ob.rotation_euler = (math.radians(90), 0, yaw)
            cd.shift_y = cfg.get("shift_y", 0.0)
        else:
            ob.rotation_euler = U.look_at_euler(pos, tgt)
        cd.shift_x = cfg.get("shift_x", 0.0)
        if cfg.get("dof"):
            cd.dof.use_dof = True
            cd.dof.focus_distance = cfg["dof"]["distance"]
            cd.dof.aperture_fstop = cfg["dof"]["fstop"]
    ob["hv_kind"] = "camera"
    ob["hv_aspect"] = cfg.get("aspect", "16:9")
    return ob


def build(spec):
    col = U.collection("Cameras")
    cams = {}
    for name, cfg in spec.get("cameras", {}).items():
        cams[name] = make_camera(name, cfg, col)
    if cams:
        bpy.context.scene.camera = next(iter(cams.values()))
    return cams
