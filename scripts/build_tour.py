"""Add the camera tour to the built scene and save it as scene/tour.blend.

The tour is defined in spec['tour']: timed waypoints (x, y, t), timed look targets, an exposure
curve (exterior <-> interior), and the front door opening. Camera height is constant and the camera
stays level (no pitch, no roll) so verticals stay vertical. Positions use a cubic Hermite spline
with Catmull-Rom tangents in time; the yaw is splined the same way. Every frame is keyed, so the
render does not depend on Blender's interpolation settings.

usage: python scripts/build_tour.py [--blend scene/house.blend] [--out scene/tour.blend] [--frames N]
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402

import spec_lib as S  # noqa: E402


def hermite(keys, t):
    """keys: [(t, value_tuple)], Catmull-Rom tangents in time, zero tangents at the ends."""
    ts = [k[0] for k in keys]
    vs = [Vector(k[1]) for k in keys]
    if t <= ts[0]:
        return vs[0].copy()
    if t >= ts[-1]:
        return vs[-1].copy()
    i = max(j for j in range(len(ts) - 1) if ts[j] <= t)
    t0, t1 = ts[i], ts[i + 1]
    dt = t1 - t0
    u = (t - t0) / dt

    def tangent(j):
        if j == 0 or j == len(ts) - 1:
            return Vector([0.0] * len(vs[0]))
        return (vs[j + 1] - vs[j - 1]) / (ts[j + 1] - ts[j - 1])

    m0, m1 = tangent(i), tangent(i + 1)
    h00 = 2 * u ** 3 - 3 * u ** 2 + 1
    h10 = u ** 3 - 2 * u ** 2 + u
    h01 = -2 * u ** 3 + 3 * u ** 2
    h11 = u ** 3 - u ** 2
    return vs[i] * h00 + m0 * (h10 * dt) + vs[i + 1] * h01 + m1 * (h11 * dt)


def smooth_keys(keys, t):
    """Piecewise smoothstep between scalar keys [(t, v)] (no overshoot, for exposure)."""
    if t <= keys[0][0]:
        return keys[0][1]
    for (ta, va), (tb, vb) in zip(keys[:-1], keys[1:]):
        if ta <= t <= tb:
            u = (t - ta) / (tb - ta)
            u = u * u * (3 - 2 * u)
            return va + (vb - va) * u
    return keys[-1][1]


def build(spec, n_frames=None):
    tour = spec["tour"]
    sc = bpy.context.scene
    fps = tour.get("fps", 24)
    N = n_frames or tour["frames"]
    sc.render.fps = fps
    sc.frame_start, sc.frame_end = 1, N
    eye = tour.get("eye", 1.55)

    path = [(p[2], (p[0], p[1])) for p in tour["path"]]
    pos = [hermite(path, f / (N - 1)) for f in range(N)]

    # yaw at each look key, from the camera position at that time; unwrap, then spline
    looks = []
    prev = None
    for t, tgt in tour["look"]:
        c = hermite(path, t)
        yaw = math.atan2(tgt[1] - c.y, tgt[0] - c.x)
        if prev is not None:
            while yaw - prev > math.pi:
                yaw -= 2 * math.pi
            while yaw - prev < -math.pi:
                yaw += 2 * math.pi
        looks.append((t, (yaw, 0.0)))
        prev = yaw

    cd = bpy.data.cameras.new("tour")
    cd.lens = tour.get("lens", 20)
    cd.sensor_width = 36
    cd.clip_start = 0.05
    cam = bpy.data.objects.new("CAM_tour", cd)
    sc.collection.objects.link(cam)
    for f in range(N):
        t = f / (N - 1)
        yaw = hermite(looks, t)[0]
        cam.location = (pos[f].x, pos[f].y, eye)
        cam.rotation_euler = (math.radians(90), 0.0, yaw - math.radians(90))
        cam.keyframe_insert("location", frame=f + 1)
        cam.keyframe_insert("rotation_euler", frame=f + 1)
        sc.view_settings.exposure = smooth_keys(tour["exposure"], t)
        sc.view_settings.keyframe_insert("exposure", frame=f + 1)

    # front door: rotate the leaf about its hinge
    dcfg = tour.get("door")
    if dcfg:
        o = S.by_id(spec["openings"])[dcfg["id"]]
        sw = S.door_swing(spec, o)
        H = Vector((sw["hinge"][0], sw["hinge"][1], 0.0))
        c = (Vector((sw["closed_end"][0], sw["closed_end"][1], 0.0)) - H).normalized()
        nrm = Vector((sw["frame"]["normal"][0], sw["frame"]["normal"][1], 0.0))
        door = bpy.data.objects[f"Door_{dcfg['id']}"]
        door.matrix_world.identity()
        door.location = H
        t0, t1 = dcfg["open"]
        for f in range(N):
            t = f / (N - 1)
            th = math.radians(dcfg["deg"]) * smooth_keys([(t0, 0.0), (t1, 1.0)], t)
            d = c * math.cos(th) + nrm * math.sin(th)
            door.rotation_euler = (0.0, 0.0, math.atan2(d.y, d.x))
            door.keyframe_insert("rotation_euler", frame=f + 1)
    for fc_owner in (cam, door if dcfg else None, sc):
        ad = getattr(fc_owner, "animation_data", None) if fc_owner else None
        if ad and ad.action:
            for fc in _fcurves(ad.action):
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"
    sc.camera = cam
    return cam, pos


def _fcurves(action):
    if hasattr(action, "fcurves") and action.fcurves is not None:
        try:
            return list(action.fcurves)
        except TypeError:
            pass
    out = []
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for bag in strip.channelbags:
                out.extend(bag.fcurves)
    return out


def clearance_report(pos, eye, n_frames):
    """Nearest wall / furniture / glazing / plant distance along the path (camera body ~0.25 m)."""
    kinds = {"wall", "garden_wall", "frame", "glass", "door", "furniture", "built_in", "lamp", "decor",
             "tree", "plant", "fence"}
    dg = bpy.context.evaluated_depsgraph_get()
    trees = []
    px0, px1 = min(p.x for p in pos), max(p.x for p in pos)
    py0, py1 = min(p.y for p in pos), max(p.y for p in pos)
    for inst in dg.object_instances:
        ob = inst.object
        src = inst.instance_object if inst.is_instance else ob
        kind = (inst.parent.original if inst.is_instance and inst.parent else src.original).get("hv_kind")
        if ob.type != "MESH" or kind not in kinds:
            continue
        if not inst.is_instance and ob.original.name.startswith("Door_front_door"):
            continue   # animated; checked separately by the door sweep
        me = src.data if inst.is_instance else ob.to_mesh()
        mw = inst.matrix_world
        vs = [mw @ v.co for v in me.vertices]
        ps = [tuple(p.vertices) for p in me.polygons]
        if not inst.is_instance:
            ob.to_mesh_clear()
        if ps:
            lo = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs)))
            hi = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
            if hi.x < px0 - 1 or lo.x > px1 + 1 or hi.y < py0 - 1 or lo.y > py1 + 1:
                continue
            trees.append((ob.original.name, BVHTree.FromPolygons(vs, ps), lo, hi))
    worst = []
    for f, p in enumerate(pos):
        best = (9.9, "")
        for z in (eye - 0.15, eye, eye + 0.15):
            q = Vector((p.x, p.y, z))
            for name, bvh, lo, hi in trees:
                if (q.x < lo.x - 1 or q.x > hi.x + 1 or q.y < lo.y - 1 or q.y > hi.y + 1
                        or q.z < lo.z - 1 or q.z > hi.z + 1):
                    continue
                hit = bvh.find_nearest(q, 1.0)
                if hit[0] is not None and hit[3] < best[0]:
                    best = (hit[3], name)
        worst.append((best[0], f + 1, best[1]))
    worst.sort()
    return worst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default=os.path.join(S.ROOT, "scene", "house.blend"))
    ap.add_argument("--out", default=os.path.join(S.ROOT, "scene", "tour.blend"))
    ap.add_argument("--frames", type=int, default=None)
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    spec = S.load_spec()
    cam, pos = build(spec, a.frames)
    if a.report:
        w = clearance_report(pos, spec["tour"].get("eye", 1.55), len(pos))
        print("closest approaches (m, frame, object):")
        for d, f, name in w[:8]:
            print(f"  {d:.2f}  f{f:4d}  {name}")
    bpy.ops.wm.save_as_mainfile(filepath=a.out, compress=True)
    print(f"tour: {len(pos)} frames at {bpy.context.scene.render.fps} fps -> {a.out}")


if __name__ == "__main__":
    main()
