"""Rebuild the whole scene from spec/house.json, starting from an empty file.

usage: python scripts/build_scene.py [--out scene/house.blend] [--light golden|dusk]
                                     [--skip garden,furniture]
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402

import architecture  # noqa: E402
import bl_util as U  # noqa: E402
import cameras  # noqa: E402
import lighting  # noqa: E402
import materials  # noqa: E402
import spec_lib as S  # noqa: E402

OPTIONAL = {}
try:
    import landscaping  # noqa: E402
    OPTIONAL["garden"] = landscaping
except ImportError:
    pass
try:
    import furniture  # noqa: E402
    OPTIONAL["furniture"] = furniture
except ImportError:
    pass


def render_defaults():
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 32
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.02
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
    sc.cycles.max_bounces = 8
    sc.cycles.diffuse_bounces = 4
    sc.cycles.glossy_bounces = 4
    sc.cycles.transmission_bounces = 8
    sc.cycles.transparent_max_bounces = 16
    sc.cycles.caustics_reflective = False
    sc.cycles.caustics_refractive = False
    sc.cycles.blur_glossy = 1.0
    sc.cycles.sample_clamp_indirect = 8.0
    sc.render.resolution_x = 640
    sc.render.resolution_y = 360
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = "PNG"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default=S.SPEC_PATH)
    ap.add_argument("--out", default=os.path.join(S.ROOT, "scene", "house.blend"))
    ap.add_argument("--light", default="golden")
    ap.add_argument("--skip", default="")
    a = ap.parse_args(argv)
    skip = set(filter(None, a.skip.split(",")))

    t0 = time.time()
    U.reset_scene()
    spec = S.load_spec(a.spec)
    mats = materials.build_all()
    architecture.build(spec, mats)
    for key, mod in OPTIONAL.items():
        if key not in skip:
            mod.build(spec, mats)
    lighting.build(spec, a.light)
    cameras.build(spec)
    render_defaults()
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=a.out, compress=True)
    n = len(bpy.data.objects)
    tris = 0
    dg = bpy.context.evaluated_depsgraph_get()
    for ob in bpy.data.objects:
        if ob.type == "MESH":
            tris += sum(len(p.vertices) - 2 for p in ob.data.polygons)
    print(f"built {n} objects, ~{tris:,} tris in {time.time() - t0:.1f}s -> {a.out}")


if __name__ == "__main__":
    main()
