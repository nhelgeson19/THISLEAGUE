"""Render one camera from the built scene.

usage: python scripts/render.py --camera approach --res 640x360 --samples 32 --out renders/x.png
       [--blend scene/house.blend] [--light golden|dusk] [--hide roof,ceilings]
       [--frames 1-300 --out renders/tour/frames/]   (animation: skips frames that exist)
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import spec_lib as S  # noqa: E402

HIDE_GROUPS = {
    "roof": lambda o: o.get("hv_kind") == "roof",
    "ceilings": lambda o: o.get("hv_kind") in ("ceiling", "fixture"),
    "garden_walls": lambda o: o.get("hv_kind") in ("garden_wall", "gate"),
    "context": lambda o: o.get("hv_kind") in ("context_tree",),
    "street": lambda o: o.name in ("Street", "Sidewalk"),
}


def log(entry):
    path = os.path.join(S.ROOT, "renders", "render_log.jsonl")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(entry) + "\n")


def setup(a):
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    sc = bpy.context.scene
    spec_cam = S.load_spec()["cameras"].get(a.camera, {})
    if a.light:
        import lighting
        lighting.build(S.load_spec(), a.light)
    lights = a.lights if a.lights is not None else ("all" if a.light == "dusk" else spec_cam.get("lights"))
    if lights:
        try:
            import furniture
            furniture.set_interior_lights(*furniture.parse_lights(lights))
        except ImportError:
            pass
    cam = bpy.data.objects.get(f"CAM_{a.camera}")
    if cam is None:
        raise SystemExit(f"no camera CAM_{a.camera}; have: " + ", ".join(o.name for o in bpy.data.objects if o.type == "CAMERA"))
    sc.camera = cam
    w, h = (int(v) for v in a.res.lower().split("x"))
    if cam.get("hv_aspect") == "1:1":
        h = w
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.resolution_percentage = 100
    sc.cycles.samples = a.samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = a.noise
    sc.cycles.use_denoising = not a.no_denoise
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
    sc.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    sc.cycles.denoising_prefilter = "ACCURATE"
    if a.time_limit:
        sc.cycles.time_limit = a.time_limit
    if a.bounces:
        dif, glo, tra, tsp = (int(v) for v in a.bounces.split(","))
        sc.cycles.diffuse_bounces, sc.cycles.glossy_bounces = dif, glo
        sc.cycles.transmission_bounces, sc.cycles.transparent_max_bounces = tra, tsp
        sc.cycles.max_bounces = max(dif, glo, tra)
    sc.render.threads_mode = "AUTO"
    sc.render.use_persistent_data = True
    for group in filter(None, a.hide.split(",")):
        test = HIDE_GROUPS[group]
        for o in bpy.data.objects:
            if test(o):
                o.hide_render = True
    if a.exposure is not None:
        sc.view_settings.exposure = a.exposure
    elif "exposure" in spec_cam:
        sc.view_settings.exposure += spec_cam["exposure"]
    return sc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default=os.path.join(S.ROOT, "scene", "house.blend"))
    ap.add_argument("--camera", required=True)
    ap.add_argument("--res", default="640x360")
    ap.add_argument("--samples", type=int, default=32)
    ap.add_argument("--noise", type=float, default=0.02)
    ap.add_argument("--out", required=True)
    ap.add_argument("--light", default=None)
    ap.add_argument("--hide", default="")
    ap.add_argument("--lights", default=None, help="artificial lights: all | none | pendant,lamp,can,soffit[@level]")
    ap.add_argument("--exposure", type=float, default=None)
    ap.add_argument("--time-limit", type=float, default=0)
    ap.add_argument("--no-denoise", action="store_true")
    ap.add_argument("--bounces", default=None,
                    help="diffuse,glossy,transmission,transparent light-path limits, e.g. 2,2,4,8 for the tour")
    ap.add_argument("--frames", default=None, help="a-b[:step]: render animation frames into --out dir")
    a = ap.parse_args()
    sc = setup(a)

    if a.frames:
        rng, _, step = a.frames.partition(":")
        f0, f1 = (int(v) for v in rng.split("-"))
        os.makedirs(a.out, exist_ok=True)
        for f in range(f0, f1 + 1, int(step or 1)):
            path = os.path.join(a.out, f"frame_{f:04d}.png")
            if os.path.exists(path) and os.path.getsize(path) > 0:
                continue
            sc.frame_set(f)
            sc.render.filepath = path + ".tmp.png"
            t = time.time()
            bpy.ops.render.render(write_still=True)
            os.replace(path + ".tmp.png", path)
            dt = time.time() - t
            print(f"frame {f} {dt:.1f}s", flush=True)
            log({"camera": a.camera, "frame": f, "res": a.res, "samples": a.samples, "bounces": a.bounces,
                 "seconds": round(dt, 1)})
        return

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    sc.render.filepath = os.path.abspath(a.out)
    t = time.time()
    bpy.ops.render.render(write_still=True)
    dt = time.time() - t
    print(f"rendered {a.camera} {a.res} {a.samples}spp in {dt:.1f}s -> {a.out}", flush=True)
    log({"camera": a.camera, "res": a.res, "samples": a.samples, "light": a.light, "lights": a.lights,
         "seconds": round(dt, 1), "out": a.out})


if __name__ == "__main__":
    main()
